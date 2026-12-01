"""SP-10 합성 Pages 예약 점검과 GitHub Secret 기반 Discord 자동 알림.

공개 합성 canonical만 조회한다. 서로 다른 예약 실행 사이의 상태는 Actions
cache에서 복원되는 SQLite 파일에 남기며, cache 유실 시 정확히 한 번 알림은
보장하지 않는다. 운영 서비스 장애로 오해되지 않도록 메시지를 구분한다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import time

from discord_alert import (
    DiscordTransport, deliver_claim, https_transport, validate_webhook_url,
)
from durable_alert_journal import DurableAlertJournal
from ops_monitor import AlertLedger, probe_external
from run_external_runner_smoke import CANONICAL_URL, FIXTURE, PINNED_SHA256


EVENT_KEY = "github-auto:synthetic-pages"


def _validate_prior_state(database: Path) -> None:
    """캐시 복원 실패를 신규 정상 원장으로 오인하지 않고 감시를 중단한다."""
    if not database.is_file():
        raise ValueError("auto_monitor_previous_state_missing")
    try:
        with sqlite3.connect(str(database), timeout=10) as conn:
            check = conn.execute("PRAGMA quick_check").fetchone()
            if check is None or check[0] != "ok":
                raise ValueError("auto_monitor_previous_state_invalid")
            conn.execute("SELECT event_id, resolved FROM alert_events LIMIT 1").fetchone()
            conn.execute("SELECT event_id, action FROM alert_journal LIMIT 1").fetchone()
    except sqlite3.DatabaseError:
        raise ValueError("auto_monitor_previous_state_invalid") from None


def _event_state(database: Path, kind: str, event_key: str = EVENT_KEY) -> dict | None:
    event_id = AlertLedger._event_id(kind, event_key)
    with sqlite3.connect(str(database), timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT resolved, last_delivered FROM alert_events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
    return dict(row) if row else None


def _is_open(database: Path, kind: str, event_key: str = EVENT_KEY) -> bool:
    state = _event_state(database, kind, event_key)
    return state is not None and not bool(state["resolved"])


def run(
    state_dir: Path, output_dir: Path, *, webhook_url: str,
    transport: DiscordTransport, probe=probe_external,
    fixture_path: Path = FIXTURE, now: int | None = None,
    sleep=time.sleep, mode: str = "pages",
    require_prior_state: bool = False,
) -> dict:
    """확정된 두 번의 관찰만 전환으로 처리하고 ACK/재시도 상태를 저장한다."""
    if mode not in ("pages", "isolated-http") or (mode == "isolated-http" and probe is probe_external):
        raise ValueError("auto_monitor_mode_invalid")
    event_key = EVENT_KEY if mode == "pages" else "github-auto:isolated-runner-http"
    target = "SP-10 synthetic Pages only" if mode == "pages" else "SP-10 isolated runner HTTP only"
    subject = "합성 Pages" if mode == "pages" else "격리 GitHub Runner HTTP 서버"
    # 비밀값 오류가 나면 네트워크/상태 기록에 영향을 주기 전에 거부한다.
    validate_webhook_url(webhook_url)
    at = int(time.time()) if now is None else now
    if type(at) is not int or at < 0:
        raise ValueError("auto_monitor_time_invalid")
    if sha256(Path(fixture_path).read_bytes()).hexdigest() != PINNED_SHA256:
        raise ValueError("auto_monitor_fixture_digest_invalid")

    state_dir = Path(state_dir)
    output_dir = Path(output_dir)
    if output_dir.exists():
        raise FileExistsError("auto_monitor_output_exists")
    if type(require_prior_state) is not bool:
        raise ValueError("auto_monitor_prior_state_policy_invalid")
    database = state_dir / "alerts.sqlite3"
    if require_prior_state:
        _validate_prior_state(database)
    state_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True)
    journal = DurableAlertJournal(database)

    samples = []
    for index in range(2):
        if index:
            sleep(2)
        try:
            response = probe(CANONICAL_URL, PINNED_SHA256, timeout=10.0)
            sample = {
                "http_status": response["status"],
                "healthy": response["healthy"],
                "reason": response["reason"],
            }
        except Exception:
            sample = {"http_status": 0, "healthy": False, "reason": "probe_exception"}
        samples.append(sample)

    healthy = [sample["healthy"] for sample in samples]
    transition = "inconclusive"
    delivery_state = "NOT_SENT"
    delivery_http_status = None
    dedup_reason = None

    if all(healthy):
        down_open = _is_open(database, "backend_down", event_key)
        recovery = _event_state(database, "backend_recovered", event_key)
        if down_open:
            journal.resolve("backend_down", event_key, at)
            transition = "recovered"
            claim = journal.observe("backend_recovered", event_key, at)
        elif recovery is not None and not recovery["resolved"] and recovery["last_delivered"] is None:
            # 지난 실행의 복구 메시지가 실패했을 때만 재시도한다.
            transition = "recovery_retry"
            claim = journal.observe("backend_recovered", event_key, at)
        else:
            transition = "healthy"
            claim = None
        if claim is not None:
            dedup_reason = claim["reason"]
            if claim["notify"]:
                result = deliver_claim(
                    journal, claim["event_id"], claim["claim_id"], at,
                    f"[CodyGallery SP-10 자동 감시] {subject} 복구 확인\n"
                    "테스트 대상 응답이 2회 연속 정상입니다. 실제 제품의 복구 알림이 아닙니다.",
                    webhook_url=webhook_url, transport=transport,
                )
                delivery_state = "ACK" if result.acknowledged else result.reason
                delivery_http_status = result.http_status
    elif not any(healthy):
        if _is_open(database, "backend_recovered", event_key):
            journal.resolve("backend_recovered", event_key, at)
        transition = "incident"
        claim = journal.observe("backend_down", event_key, at)
        dedup_reason = claim["reason"]
        if claim["notify"]:
            result = deliver_claim(
                journal, claim["event_id"], claim["claim_id"], at,
                f"[CodyGallery SP-10 자동 감시] {subject} 응답 오류\n"
                "동일 테스트 대상에 대한 2회 연속 점검이 실패했습니다. "
                "실제 제품 장애 알림이 아닙니다.",
                webhook_url=webhook_url, transport=transport,
            )
            delivery_state = "ACK" if result.acknowledged else result.reason
            delivery_http_status = result.http_status
        else:
            delivery_state = "DEDUPLICATED"

    status = "PASS" if transition in ("healthy", "recovered", "recovery_retry") and (
        delivery_state in ("ACK", "NOT_SENT", "DEDUPLICATED")
    ) else "FAIL"
    report = {
        "status": status,
        "checked_at_utc": datetime.fromtimestamp(at, timezone.utc).isoformat(),
        "target": target,
        "samples": samples,
        "transition": transition,
        "discord_delivery": delivery_state,
        "discord_http_status": delivery_http_status,
        "dedup_reason": dedup_reason,
        "run_state_storage": "GitHub Actions cache (eviction possible)",
        "prior_state_required": require_prior_state,
        "prior_state_validated": require_prior_state,
        "actual_product_outage": "NOT_RUN",
        "actual_channel_visual_confirmation": "NOT_RUN",
    }
    (output_dir / "result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--require-prior-state", action="store_true")
    args = parser.parse_args()
    try:
        report = run(
            args.state_dir, args.output,
            webhook_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
            transport=https_transport,
            require_prior_state=args.require_prior_state,
        )
    except (ValueError, FileExistsError, OSError, sqlite3.DatabaseError):
        # 예외 메시지에 비밀값이 포함되어도 출력하지 않는다.
        print('{"status":"BLOCKED","reason":"monitor_configuration_or_state_invalid"}')
        raise SystemExit(2)
    print(json.dumps({
        "status": report["status"], "transition": report["transition"],
        "discord_delivery": report["discord_delivery"],
    }, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
