"""SP-10 외부 HTTP 감지와 합성 알림 중복/재시도 리허설."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import urlsplit

from ops_monitor import AlertLedger, EVENT_TYPES, probe_external


def run(base_url: str, expected_sha256: str, output: Path) -> dict:
    if output.exists():
        raise FileExistsError("monitor_evidence_path_exists")
    host = urlsplit(base_url).hostname
    if not host:
        raise ValueError("monitor_base_url_invalid")
    healthy = probe_external(base_url.rstrip("/") + "/", expected_sha256)
    failed = probe_external(f"https://deadbeef.{host}/", expected_sha256)

    ledger = AlertLedger(dedup_seconds=3600, retry_seconds=60)
    checks = []
    for index, kind in enumerate(sorted(EVENT_TYPES)):
        event = ledger.observe(kind, f"synthetic-{index}", 1000)
        checks.append({"case": f"{kind}_first_notifies", "pass": event["notify"]})
        if kind == "backend_down":
            ledger.delivery(event["event_id"], False, 1000)
            early = ledger.observe(kind, f"synthetic-{index}", 1059)
            due = ledger.observe(kind, f"synthetic-{index}", 1060)
            checks.append({"case": "failed_delivery_backoff", "pass": not early["notify"]})
            checks.append({"case": "failed_delivery_retries", "pass": due["notify"]})
            ledger.delivery(event["event_id"], True, 1060)
        else:
            ledger.delivery(event["event_id"], True, 1000)
        duplicate = ledger.observe(kind, f"synthetic-{index}", 1100)
        checks.append({"case": f"{kind}_duplicate_suppressed", "pass": not duplicate["notify"]})

    backend_key = f"synthetic-{sorted(EVENT_TYPES).index('backend_down')}"
    ledger.resolve("backend_down", backend_key, 1200)
    recurrence = ledger.observe("backend_down", backend_key, 1201)
    checks.append({"case": "resolved_backend_recurrence_notifies", "pass": recurrence["notify"]})
    checks.append({"case": "external_expected_content_up", "pass": healthy["healthy"]})
    checks.append({"case": "external_unavailable_deployment_detected", "pass": not failed["healthy"]})

    result = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "SP-10 synthetic alert ledger + external owned Pages probe; no Discord delivery",
        "external_healthy_probe": healthy,
        "external_failure_probe": failed,
        "checks": checks,
        "actual_discord_delivery": False,
        "actual_full_app_shutdown": False,
        "status": "PASS" if all(row["pass"] for row in checks) else "FAIL",
    }
    result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    output.mkdir(parents=True)
    (output / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    value = run(args.base_url, args.expected_sha256, args.output)
    print(json.dumps({
        "status": value["status"],
        "passed": sum(row["pass"] for row in value["checks"]),
        "total": len(value["checks"]),
        "healthy_http": value["external_healthy_probe"]["status"],
        "failure_http": value["external_failure_probe"]["status"],
    }, ensure_ascii=False))
    raise SystemExit(0 if value["status"] == "PASS" else 2)
