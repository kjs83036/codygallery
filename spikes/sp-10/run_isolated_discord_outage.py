"""격리된 실제 HTTP 503→200과 SP-10 Discord 자동 경보 경로를 통합 검증한다.

GitHub Runner의 127.0.0.1 서버에만 장애를 주입한다. Cloudflare/AWS/제품을
변경하지 않으며 실제 Discord 전송은 연결된 GitHub Secret이 있을 때만 실행한다.
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time
from urllib.error import HTTPError
from urllib.request import urlopen

from discord_alert import DiscordTransport, https_transport, validate_webhook_url
from ops_monitor import classify_response
from run_discord_auto_monitor import run as monitor_run
from run_external_runner_smoke import FIXTURE


PHASES = (
    ("healthy", True, "healthy", "NOT_SENT", 200),
    ("incident", False, "incident", "ACK", 503),
    ("duplicate", False, "incident", "DEDUPLICATED", 503),
    ("recovered", True, "recovered", "ACK", 200),
    ("stable", True, "healthy", "NOT_SENT", 200),
)


def run(output: Path, *, webhook_url: str, transport: DiscordTransport,
        now: int | None = None) -> dict:
    """실제 loopback HTTP 왕복·SQLite·Discord ACK를 하나의 실행에서 확인한다."""
    validate_webhook_url(webhook_url)
    if output.exists():
        raise FileExistsError("isolated_outage_output_exists")
    output.mkdir(parents=True)
    payload = FIXTURE.read_bytes()
    server_state = {"healthy": True}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/healthz":
                self.send_error(404)
                return
            is_healthy = server_state["healthy"]
            data = payload if is_healthy else b"isolated outage"
            self.send_response(200 if is_healthy else 503)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, _format, *_args):
            pass

    observations = []
    checks = []
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        loopback = f"http://127.0.0.1:{server.server_address[1]}/healthz"

        def real_http_probe(_canonical: str, expected_sha256: str,
                            timeout: float) -> dict:
            try:
                with urlopen(loopback, timeout=timeout) as response:
                    return classify_response(
                        response.status, response.read(), expected_sha256,
                    )
            except HTTPError as response:
                return classify_response(
                    response.code, response.read(), expected_sha256,
                )

        try:
            started = int(time.time()) if now is None else now
            for index, (name, healthy, transition, delivery, status) in enumerate(PHASES):
                server_state["healthy"] = healthy
                result = monitor_run(
                    output / "state", output / name,
                    webhook_url=webhook_url, transport=transport,
                    probe=real_http_probe, mode="isolated-http",
                    now=started + index * 10, sleep=lambda _: time.sleep(0.1),
                )
                observations.append({
                    "phase": name,
                    "samples": result["samples"],
                    "transition": result["transition"],
                    "discord_delivery": result["discord_delivery"],
                    "discord_http_status": result["discord_http_status"],
                })
                passed = (
                    result["transition"] == transition
                    and result["discord_delivery"] == delivery
                    and all(sample["http_status"] == status for sample in result["samples"])
                    and all(sample["healthy"] is healthy for sample in result["samples"])
                )
                checks.append({"case": name, "pass": passed})
                if not passed:
                    # 장애 ACK가 없으면 오해를 부를 복구 메시지를 발송하지 않는다.
                    break
        finally:
            server.shutdown()
            thread.join(timeout=5)

    report = {
        "status": "PASS" if len(checks) == len(PHASES) and all(c["pass"] for c in checks) else "FAIL",
        "scope": "GitHub Runner 격리 loopback HTTP 503/200 + 실제 Discord 웹훅",
        "checks": checks,
        "observations": observations,
        "actual_http_outage": True,
        "actual_product_or_cloud_outage": "NOT_RUN",
        "scheduled_trigger": "NOT_RUN",
        "cross_run_durable_journal": "NOT_RUN",
        "channel_visual_confirmation": "NOT_RUN",
    }
    (output / "result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(
            args.output, webhook_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
            transport=https_transport,
        )
    except (ValueError, FileExistsError, OSError):
        print('{"status":"BLOCKED","reason":"isolated_outage_configuration_invalid"}')
        raise SystemExit(2)
    print(json.dumps({
        "status": report["status"],
        "checks_passed": sum(check["pass"] for check in report["checks"]),
        "checks_total": len(report["checks"]),
    }))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
