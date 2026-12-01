"""SP-10 SQLite 알림 원장의 독립 프로세스 재시작 합성 리허설."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from durable_alert_journal import DurableAlertJournal


def child_action(args) -> dict | list:
    store = DurableAlertJournal(args.db, lease_seconds=30)
    try:
        if args.worker == "observe":
            return store.observe("backend_down", "synthetic-app", args.at)
        if args.worker == "delivery":
            store.delivery(args.event_id, args.claim_id, args.success, args.at)
            return {"delivered": True}
        if args.worker == "resolve":
            store.resolve("backend_down", "synthetic-app", args.at)
            return {"resolved": True}
        return store.history()
    except ValueError as exc:
        return {"error": str(exc)}


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError("monitor_evidence_path_exists")
    started = datetime.now(timezone.utc).isoformat()
    checks = []

    with TemporaryDirectory(prefix="sp10-monitor-durable-") as directory:
        database = Path(directory) / "monitor.sqlite3"
        processes = 0

        def worker(action: str, at: int | None = None, **kwargs):
            nonlocal processes
            command = [
                sys.executable, str(Path(__file__).resolve()),
                "--worker", action, "--db", str(database),
            ]
            if at is not None:
                command.extend(("--at", str(at)))
            for name, value in kwargs.items():
                command.extend((f"--{name.replace('_', '-')}", str(value).lower() if isinstance(value, bool) else str(value)))
            completed = subprocess.run(command, capture_output=True, text=True, timeout=10, check=True)
            processes += 1
            return json.loads(completed.stdout)

        first = worker("observe", 100)
        checks.append({"case": "initial_claim", "pass": first["notify"]})
        blocked = worker("observe", 129)
        checks.append({"case": "separate_process_inflight_suppressed", "pass": not blocked["notify"] and blocked["reason"] == "inflight"})
        expired_ack = worker("delivery", 130, event_id=first["event_id"], claim_id=first["claim_id"], success=True)
        checks.append({"case": "expired_ack_denied_without_reclaim", "pass": expired_ack == {"error": "alert_claim_stale"}})
        reclaimed = worker("observe", 130)
        checks.append({"case": "crash_recovery_at_lease_boundary", "pass": reclaimed["notify"] and reclaimed["claim_id"] != first["claim_id"]})
        stale = worker("delivery", 131, event_id=first["event_id"], claim_id=first["claim_id"], success=True)
        checks.append({"case": "superseded_claim_ack_rejected", "pass": stale == {"error": "alert_claim_stale"}})
        delivered = worker("delivery", 131, event_id=reclaimed["event_id"], claim_id=reclaimed["claim_id"], success=True)
        checks.append({"case": "current_claim_ack_persisted", "pass": delivered == {"delivered": True}})
        suppressed = worker("observe", 3730)
        checks.append({"case": "restart_dedup_window", "pass": not suppressed["notify"] and suppressed["reason"] == "deduplicated"})
        later = worker("observe", 3731)
        checks.append({"case": "restart_dedup_boundary", "pass": later["notify"] and later["reason"] == "dedup_window_elapsed"})
        worker("resolve", 3732)
        recurrence = worker("observe", 3733)
        checks.append({"case": "resolved_incident_recurs", "pass": recurrence["notify"] and recurrence["reason"] == "reopened"})
        history = worker("history")
        checks.append({
            "case": "durable_audit_history",
            "pass": len(history) == 13
            and [row["sequence"] for row in history] == list(range(1, 14))
            and history[-1]["incident"] == 2
            and sum(row["action"] == "claimed" for row in history) == 4,
        })

    result = {
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "SP-10 SQLite monitor durability and cross-process synthetic delivery; no remote probing",
        "separate_processes": processes,
        "journal_entries": len(history),
        "journal_actions": [row["action"] for row in history],
        "checks": checks,
        "actual_discord_delivery": False,
        "actual_full_app_shutdown": False,
        "actual_external_monitor_scheduler": False,
        "status": "PASS" if all(row["pass"] for row in checks) else "FAIL",
    }
    output.mkdir(parents=True)
    (output / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--worker", choices=("observe", "delivery", "resolve", "history"))
    parser.add_argument("--db", type=Path)
    parser.add_argument("--at", type=int)
    parser.add_argument("--event-id")
    parser.add_argument("--claim-id")
    parser.add_argument("--success", choices=("true", "false"))
    args = parser.parse_args()
    if args.worker is not None:
        if args.db is None:
            parser.error("--worker requires --db")
        args.success = args.success == "true"
        print(json.dumps(child_action(args)))
    else:
        if args.output is None:
            parser.error("--output is required")
        result = run(args.output)
        print(json.dumps({
            "status": result["status"],
            "passed": sum(check["pass"] for check in result["checks"]),
            "total": len(result["checks"]),
            "separate_processes": result["separate_processes"],
        }))
        raise SystemExit(0 if result["status"] == "PASS" else 2)
