"""GitHub Actions 수동 실행에서만 사용하는 SP-10 Discord 실제 송신 검사.

가상 장애와 가상 복구 메시지를 각각 한 번 전송한다. 실제 장애를 만들지
않으며 비밀 URL·메시지 본문·Discord 응답 원문을 출력하거나 보관하지 않는다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time

from discord_alert import (
    DiscordTransport, deliver_claim, https_transport, validate_webhook_url,
)
from durable_alert_journal import DurableAlertJournal


def run(
    output: Path, *, webhook_url: str, run_id: str,
    transport: DiscordTransport, now: int | None = None,
) -> dict:
    """ACK 2회와 재연결된 SQLite의 알림 중복 억제를 확인한다."""
    if type(run_id) is not str or re.fullmatch(r"[0-9]{1,20}", run_id) is None:
        raise ValueError("discord_smoke_run_id_invalid")
    validate_webhook_url(webhook_url)
    at = int(time.time()) if now is None else now
    if type(at) is not int or at < 0:
        raise ValueError("discord_smoke_time_invalid")
    output = Path(output)
    if output.exists():
        raise FileExistsError("discord_smoke_output_exists")
    output.mkdir(parents=True)
    journal_path = output / "journal.sqlite3"
    journal = DurableAlertJournal(journal_path)
    key = f"discord-smoke:{run_id}"

    down = journal.observe("backend_down", key, at)
    failure_delivery = deliver_claim(
        journal, down["event_id"], down["claim_id"], at,
        f"[CodyGallery SP-10 테스트] 가상 장애 알림 (실제 서비스 장애 없음)\n"
        f"GitHub Actions 실행 번호: {run_id}",
        webhook_url=webhook_url, transport=transport,
    )

    # 실제 ACK가 없으면 복구가 발생했다고 주장하는 메시지를 보내지 않는다.
    deduplicated = False
    recovered = False
    recovery_delivery = None
    recovery_deduplicated = False
    if failure_delivery.acknowledged:
        # 새로운 SQLite 연결에서도 같은 장애 사건에 대한 추가 POST를 막는다.
        restarted = DurableAlertJournal(journal_path)
        again = restarted.observe("backend_down", key, at + 1)
        deduplicated = not again["notify"] and again["reason"] == "deduplicated"
        if deduplicated:
            restarted.resolve("backend_down", key, at + 2)
            recovered = True
            recovery = restarted.observe("backend_recovered", key, at + 3)
            recovery_delivery = deliver_claim(
                restarted, recovery["event_id"], recovery["claim_id"], at + 3,
                f"[CodyGallery SP-10 테스트] 가상 복구 알림 (실제 서비스 장애 없음)\n"
                f"GitHub Actions 실행 번호: {run_id}",
                webhook_url=webhook_url, transport=transport,
            )
            if recovery_delivery.acknowledged:
                after_recovery = DurableAlertJournal(journal_path)
                duplicate = after_recovery.observe("backend_recovered", key, at + 4)
                recovery_deduplicated = (
                    not duplicate["notify"] and duplicate["reason"] == "deduplicated"
                )

    passed = (
        failure_delivery.acknowledged and deduplicated and recovered
        and recovery_delivery is not None and recovery_delivery.acknowledged
        and recovery_deduplicated
    )
    result = {
        "status": "PASS" if passed else "FAIL",
        "run_id": run_id,
        "checked_at_utc": datetime.fromtimestamp(at, timezone.utc).isoformat(),
        "synthetic_incident_only": True,
        "incident_acknowledged": failure_delivery.acknowledged,
        "incident_http_status": failure_delivery.http_status,
        "incident_reason": failure_delivery.reason,
        "incident_deduplicated_after_reopen": deduplicated,
        "incident_resolved_in_journal": recovered,
        "recovery_acknowledged": (
            recovery_delivery.acknowledged if recovery_delivery else False
        ),
        "recovery_http_status": (
            recovery_delivery.http_status if recovery_delivery else None
        ),
        "recovery_reason": recovery_delivery.reason if recovery_delivery else "not_sent",
        "recovery_deduplicated_after_reopen": recovery_deduplicated,
        "real_cloud_app_off": "NOT_RUN",
        "cross_workflow_run_deduplication": "NOT_RUN",
        "discord_channel_visual_confirmation": "NOT_RUN",
    }
    (output / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--send", action="store_true", help="실제 Discord에 2회 테스트 송신")
    args = parser.parse_args()
    if not args.send:
        parser.error("실제 송신에는 --send가 필요합니다")
    secret = os.environ.get("DISCORD_WEBHOOK_URL", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    try:
        report = run(args.output, webhook_url=secret, run_id=run_id,
                     transport=https_transport)
    except (ValueError, FileExistsError):
        # GitHub Actions 로그에 예외값·비밀 URL은 기록하지 않는다.
        print('{"status":"BLOCKED","reason":"webhook_configuration_or_output_invalid"}')
        raise SystemExit(2)
    print(json.dumps({
        "status": report["status"],
        "incident_acknowledged": report["incident_acknowledged"],
        "incident_deduplicated": report["incident_deduplicated_after_reopen"],
        "recovery_acknowledged": report["recovery_acknowledged"],
        "recovery_deduplicated": report["recovery_deduplicated_after_reopen"],
    }, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
