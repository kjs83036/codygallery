"""SP-10 격리 로컬 Django 전체 종료·재기동과 장애 알림 전이를 검증한다."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from ops_monitor import AlertLedger, classify_response


DJANGO_MANAGE = Path(__file__).resolve().parents[1] / "sp-01" / "app" / "manage.py"


def _probe(port: int) -> dict:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/healthz/", headers={"Host": "127.0.0.1"})
        response = connection.getresponse()
        data = response.read(4096)
        return {"status": response.status, "body": data, "reason": "response"}
    except (OSError, http.client.HTTPException) as exc:
        return {"status": 0, "body": b"", "reason": type(exc).__name__}
    finally:
        connection.close()


def _start(port: int) -> subprocess.Popen:
    env = os.environ.copy()
    for name in ("SP01_ENV", "DATABASE_URL", "DJANGO_SECRET_KEY", "ALLOWED_HOSTS"):
        env.pop(name, None)
    process = subprocess.Popen(
        [sys.executable, str(DJANGO_MANAGE), "runserver", "--noreload",
         f"127.0.0.1:{port}"],
        cwd=str(DJANGO_MANAGE.parent), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
    )
    ready = False
    try:
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError("isolated_django_exited_before_ready")
            probe = _probe(port)
            if probe["status"] == 200:
                ready = True
                return process
            time.sleep(0.1)
        raise TimeoutError("isolated_django_not_ready")
    finally:
        if not ready:
            _stop(process)


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError("evidence_path_exists")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = None
    checks = []
    started = datetime.now(timezone.utc).isoformat()
    ledger = AlertLedger(dedup_seconds=3600, retry_seconds=60)
    try:
        process = _start(port)
        first = _probe(port)
        expected_digest = sha256(first["body"]).hexdigest()
        checks.append({"case": "real_django_initial_200", "pass": first["status"] == 200})
        checks.append({
            "case": "real_django_expected_health",
            "pass": json.loads(first["body"]).get("status") == "ok",
        })
        checks.append({
            "case": "real_django_initial_bytes",
            "pass": classify_response(first["status"], first["body"], expected_digest)["healthy"],
        })
        _stop(process)
        checks.append({"case": "django_process_exited", "pass": process.poll() is not None})
        outage = [_probe(port) for _ in range(2)]
        checks.append({
            "case": "real_django_off_connection_failure",
            "pass": all(item["status"] == 0 for item in outage),
        })
        first_alert = ledger.observe("backend_down", "local-django-synthetic", 1000)
        checks.append({"case": "real_outage_notifies", "pass": first_alert["notify"]})
        ledger.delivery(first_alert["event_id"], True, 1000)
        repeat = ledger.observe("backend_down", "local-django-synthetic", 1001)
        checks.append({"case": "real_outage_deduplicated", "pass": not repeat["notify"]})
        process = _start(port)
        recovered = _probe(port)
        checks.append({
            "case": "real_django_restarted_200_same_bytes",
            "pass": classify_response(
                recovered["status"], recovered["body"], expected_digest,
            )["healthy"],
        })
        ledger.resolve("backend_down", "local-django-synthetic", 1100)
        _stop(process)
        second_outage = _probe(port)
        checks.append({"case": "real_django_second_shutdown", "pass": second_outage["status"] == 0})
        recurrence = ledger.observe("backend_down", "local-django-synthetic", 1101)
        checks.append({"case": "new_outage_after_recovery_notifies", "pass": recurrence["notify"]})
    finally:
        if process is not None:
            _stop(process)

    result = {
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "isolated 127.0.0.1 Django synthetic app only; no cloud shutdown",
        "checks": checks,
        "first_off": [{"status": item["status"], "reason": item["reason"]} for item in outage],
        "second_off": {"status": second_outage["status"], "reason": second_outage["reason"]},
        "expected_health_sha256": expected_digest,
        "actual_local_django_app_shutdown": True,
        "actual_full_cloud_app_shutdown": False,
        "actual_discord_delivery": False,
        "status": "PASS" if all(item["pass"] for item in checks) else "FAIL",
    }
    output.mkdir(parents=True)
    (output / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(row["pass"] for row in result["checks"]),
        "total": len(result["checks"]),
        "off_reason": result["first_off"][0]["reason"],
        "restart": True,
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
