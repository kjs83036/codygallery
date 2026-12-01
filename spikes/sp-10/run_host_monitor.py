"""SP-10 합성 Pages의 Windows 예약 감지와 실행 간 SQLite 원장.

로컬 PC에서 실제 HTTPS만 읽는다. 장애 사건은 기록하되 전송기가 없는
상태에서 Discord 전달 성공으로 표시하지 않는다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from durable_alert_journal import DurableAlertJournal
from ops_monitor import AlertLedger, probe_external
from run_external_runner_smoke import CANONICAL_URL, FIXTURE, PINNED_SHA256


EVENT_KIND = "backend_down"
EVENT_KEY = "host-readonly:canonical"


def _is_open(db: Path) -> bool:
    event_id = AlertLedger._event_id(EVENT_KIND, EVENT_KEY)
    with sqlite3.connect(str(db), timeout=10) as connection:
        state = connection.execute(
            "SELECT resolved FROM alert_events WHERE event_id = ?", (event_id,),
        ).fetchone()
    return state is not None and not bool(state[0])


def run(
    state_dir: Path, *, probe=probe_external, now: int | None = None,
    fixture_path: Path = FIXTURE,
) -> dict:
    """서로 다른 실행이 동일 원장에 점검 이력과 사건을 보존한다."""
    at = int(time.time()) if now is None else now
    if type(at) is not int or at < 0:
        raise ValueError("monitor_time_invalid")
    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    db = state_dir / "monitor.sqlite3"
    journal = DurableAlertJournal(db)
    fixture_valid = sha256(Path(fixture_path).read_bytes()).hexdigest() == PINNED_SHA256

    if fixture_valid:
        try:
            response = probe(CANONICAL_URL, PINNED_SHA256, timeout=10.0)
        except Exception as exc:
            response = {
                "url": CANONICAL_URL, "healthy": False, "status": 0,
                "sha256": "", "reason": type(exc).__name__,
            }
    else:
        response = {
            "url": CANONICAL_URL, "healthy": False, "status": 0,
            "sha256": "", "reason": "repository_fixture_digest_changed",
        }

    transition = "healthy"
    claim_reason = None
    if response["healthy"]:
        if _is_open(db):
            journal.resolve(EVENT_KIND, EVENT_KEY, at)
            transition = "recovered"
    else:
        claim = journal.observe(EVENT_KIND, EVENT_KEY, at)
        claim_reason = claim["reason"]
        transition = "incident" if claim["notify"] else "still_down"

    run_id = uuid4().hex
    result = {
        "run_id": run_id,
        "checked_at_utc": datetime.fromtimestamp(at, timezone.utc).isoformat(),
        "canonical_url": CANONICAL_URL,
        "expected_sha256": PINNED_SHA256,
        "fixture_valid": fixture_valid,
        "response": response,
        "transition": transition,
        "claim_reason": claim_reason,
        "actual_discord_delivery": "NOT_RUN",
        "actual_cloud_app_off": "NOT_RUN",
        "monitor_host": "Windows 외부 PC (클라우드 앱과 별도)",
        "status": "PASS" if response["healthy"] else "FAIL",
    }

    with sqlite3.connect(str(db), timeout=10) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS monitor_runs (
                run_id TEXT PRIMARY KEY,
                checked_at_utc TEXT NOT NULL,
                healthy INTEGER NOT NULL,
                http_status INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                reason TEXT NOT NULL,
                transition TEXT NOT NULL
            )
        """)
        connection.execute(
            "INSERT INTO monitor_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, result["checked_at_utc"], int(response["healthy"]),
             response["status"], response["sha256"], response["reason"], transition),
        )
        result["persistent_runs"] = connection.execute(
            "SELECT COUNT(*) FROM monitor_runs",
        ).fetchone()[0]
        connection.commit()

    output = state_dir / "runs"
    output.mkdir(exist_ok=True)
    (output / f"{run_id}.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.state_dir)
    print(json.dumps({
        "status": report["status"], "run_id": report["run_id"],
        "persistent_runs": report["persistent_runs"],
        "transition": report["transition"],
    }, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
