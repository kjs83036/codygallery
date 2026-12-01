"""SP-10 10-D 읽기 전용 외부 HTTPS 점검과 SQLite 상태 지속 리허설."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit

from durable_alert_journal import DurableAlertJournal
from ops_monitor import AlertLedger, probe_external, validate_monitor_url


EVENT_KIND = "backend_down"
KEY_PREFIX = "external-probe-sim:"


def _event_key(key: str) -> str:
    if not isinstance(key, str) or not key or len(KEY_PREFIX + key) > 100:
        raise ValueError("monitor_key_invalid")
    value = KEY_PREFIX + key
    AlertLedger._event_id(EVENT_KIND, value)
    return value


def _is_open(journal: DurableAlertJournal, key: str) -> bool:
    event_id = AlertLedger._event_id(EVENT_KIND, key)
    connection = sqlite3.connect(str(journal.path), timeout=10)
    try:
        row = connection.execute(
            "SELECT resolved FROM alert_events WHERE event_id = ?", (event_id,),
        ).fetchone()
        return row is not None and not bool(row[0])
    finally:
        connection.close()


def check_once(
    journal: DurableAlertJournal, url: str, digest: str, key: str,
    *, now: int | None = None, timeout: float = 10.0,
) -> dict:
    """외부 GET 결과를 기록한다. 알림 ACK는 로컬 모의 수신만 뜻한다."""
    event_key = _event_key(key)
    checked_at_utc = datetime.now(timezone.utc).isoformat()
    started_at = time.perf_counter()
    probe = probe_external(url, digest, timeout=timeout)
    duration_ms = round((time.perf_counter() - started_at) * 1000, 3)
    at = int(time.time()) if now is None else now
    if probe["healthy"]:
        recovered = _is_open(journal, event_key)
        if recovered:
            journal.resolve(EVENT_KIND, event_key, at)
        return {
            "at_utc": datetime.fromtimestamp(at, timezone.utc).isoformat(),
            "checked_at_utc": checked_at_utc, "duration_ms": duration_ms,
            "probe": probe, "transition": "recovered" if recovered else "healthy",
            "notify": False, "reason": "healthy", "sink": "none",
        }

    claimed = journal.observe(EVENT_KIND, event_key, at)
    if claimed["notify"]:
        # 모의 수신 성공은 이 SQLite 원장에만 기록한다. 실제 채널 전송은 없다.
        journal.delivery(claimed["event_id"], claimed["claim_id"], True, at)
    return {
        "at_utc": datetime.fromtimestamp(at, timezone.utc).isoformat(),
        "checked_at_utc": checked_at_utc, "duration_ms": duration_ms,
        "probe": probe,
        "transition": "incident" if claimed["notify"] else "still_down",
        "notify": claimed["notify"], "reason": claimed["reason"],
        "sink": "sqlite_simulated_ack" if claimed["notify"] else "none",
    }


def run_worker(
    database: Path, url: str, digest: str, key: str,
    *, count: int = 1, interval_ms: int = 200, timeout: float = 10.0,
    sleeper=time.sleep,
) -> dict:
    validate_monitor_url(url)
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("expected_digest_invalid")
    _event_key(key)
    if type(count) is not int or not 1 <= count <= 100:
        raise ValueError("monitor_count_invalid")
    if type(interval_ms) is not int or not 0 <= interval_ms <= 60000:
        raise ValueError("monitor_interval_invalid")
    if not 0 < timeout <= 30:
        raise ValueError("monitor_timeout_invalid")

    journal = DurableAlertJournal(database)
    samples = []
    for index in range(count):
        if index:
            sleeper(interval_ms / 1000)
        samples.append(check_once(journal, url, digest, key, timeout=timeout))
    return {"pid": os.getpid(), "samples": samples}


def run_smoke(base_url: str, expected_sha256: str, output: Path) -> dict:
    """실제 Pages 읽기 + 별도 프로세스 재시작 + 합성 장애/복구를 확인한다."""
    if output.exists():
        raise FileExistsError("monitor_evidence_path_exists")
    validate_monitor_url(base_url)
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected_digest_invalid")
    parts = urlsplit(base_url)
    if parts.path not in ("", "/") or parts.hostname.count(".") != 2:
        raise ValueError("monitor_canonical_url_required")
    canonical = f"https://{parts.hostname}/"
    unavailable_alias = f"https://deadbeef.{parts.hostname}/"
    validate_monitor_url(unavailable_alias)
    injected_wrong_digest = "0" * 64 if expected_sha256 != "0" * 64 else "1" * 64
    started = datetime.now(timezone.utc).isoformat()

    with TemporaryDirectory(prefix="sp10-external-monitor-") as directory:
        database = Path(directory) / "journal.sqlite3"
        runs: dict[str, dict] = {}

        def child(name: str, url: str, digest: str, key: str, count: int = 1):
            command = [
                sys.executable, str(Path(__file__).resolve()),
                "--worker", "--db", str(database), "--url", url,
                "--expected-sha256", digest, "--key", key,
                "--count", str(count), "--interval-ms", "100",
            ]
            completed = subprocess.run(
                command, capture_output=True, text=True, timeout=60, check=True,
            )
            runs[name] = json.loads(completed.stdout)

        child("healthy_baseline", canonical, expected_sha256, "canonical", 2)
        child("synthetic_digest_failure", canonical, injected_wrong_digest, "canonical", 2)
        child("failure_after_restart", canonical, injected_wrong_digest, "canonical")
        child("digest_restored", canonical, expected_sha256, "canonical")
        child("failure_reopened", canonical, injected_wrong_digest, "canonical")
        child("recovered_again", canonical, expected_sha256, "canonical")
        child("unavailable_alias", unavailable_alias, expected_sha256, "missing-alias", 2)
        child("alias_after_restart", unavailable_alias, expected_sha256, "missing-alias")
        history = DurableAlertJournal(database).history()

    def sample(name: str, index: int = 0) -> dict:
        return runs[name]["samples"][index]

    canonical_spacing_ms = round((
        datetime.fromisoformat(sample("healthy_baseline", 1)["checked_at_utc"])
        - datetime.fromisoformat(sample("healthy_baseline")["checked_at_utc"])
    ).total_seconds() * 1000, 3)

    checks = [
        {"case": "canonical_real_https_healthy", "pass": all(
            s["probe"]["healthy"] and s["probe"]["status"] == 200
            and s["probe"]["sha256"] == expected_sha256
            for s in runs["healthy_baseline"]["samples"]
        )},
        {"case": "periodic_two_real_checks", "pass": len(runs["healthy_baseline"]["samples"]) == 2
         and len(runs["unavailable_alias"]["samples"]) == 2
         and canonical_spacing_ms >= 100},
        {"case": "injected_digest_incident", "pass":
         sample("synthetic_digest_failure")["notify"]
         and sample("synthetic_digest_failure")["reason"] == "new"
         and sample("synthetic_digest_failure")["probe"]["reason"] == "body_mismatch"},
        {"case": "same_process_duplicate_suppressed", "pass":
         not sample("synthetic_digest_failure", 1)["notify"]
         and sample("synthetic_digest_failure", 1)["reason"] == "deduplicated"},
        {"case": "restart_duplicate_suppressed", "pass":
         not sample("failure_after_restart")["notify"]
         and sample("failure_after_restart")["reason"] == "deduplicated"},
        {"case": "healthy_recovery_resolved", "pass":
         sample("digest_restored")["transition"] == "recovered"
         and sample("digest_restored")["probe"]["healthy"]},
        {"case": "reopened_new_incident", "pass":
         sample("failure_reopened")["notify"]
         and sample("failure_reopened")["reason"] == "reopened"},
        {"case": "second_recovery", "pass":
         sample("recovered_again")["transition"] == "recovered"},
        {"case": "unknown_alias_real_http_404", "pass": all(
            not s["probe"]["healthy"] and s["probe"]["status"] == 404
            for s in runs["unavailable_alias"]["samples"]
        )},
        {"case": "alias_repeated_and_restarted_deduplicated", "pass":
         sample("unavailable_alias")["notify"]
         and not sample("unavailable_alias", 1)["notify"]
         and not sample("alias_after_restart")["notify"]
         and sample("alias_after_restart")["reason"] == "deduplicated"},
        {"case": "sqlite_incident_journal", "pass":
         sum(row["action"] == "claimed" for row in history) == 3
         and sum(row["action"] == "delivery_succeeded" for row in history) == 3
         and sum(row["action"] == "resolved" for row in history) == 2
         and sum(row["action"] == "reopened" for row in history) == 1},
        {"case": "distinct_processes", "pass": len(runs) == 8
         and len({value["pid"] for value in runs.values()}) == 8},
    ]
    result = {
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "SP-10 합성 Pages HTTPS 읽기 및 재시작 가능한 SQLite 모의 경보",
        "canonical_url": canonical, "missing_alias_url": unavailable_alias,
        "expected_sha256": expected_sha256,
        "synthetic_fault": "canonical 응답은 유지하고 기대 SHA-256만 의도적으로 불일치시킴",
        "separate_processes": len(runs),
        "https_probes": sum(len(run["samples"]) for run in runs.values()),
        "canonical_sample_spacing_ms": canonical_spacing_ms,
        "journal_entries": len(history),
        "checks": checks, "runs": runs,
        "actual_discord_delivery": "NOT_RUN",
        "actual_cloud_app_off": "NOT_RUN",
        "continuous_external_scheduler": "NOT_RUN",
        "off_host_journal": "NOT_RUN",
        "status": "PASS" if all(check["pass"] for check in checks) else "FAIL",
    }
    output.mkdir(parents=True)
    (output / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    (output / "journal.json").write_text(
        json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--db", type=Path)
    parser.add_argument("--url")
    parser.add_argument("--key")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--interval-ms", type=int, default=200)
    parser.add_argument("--base-url")
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.worker:
        if not args.db or not args.url or not args.key or args.output or args.base_url:
            parser.error("worker requires --db, --url, --key; no --output/--base-url")
        print(json.dumps(run_worker(
            args.db, args.url, args.expected_sha256, args.key,
            count=args.count, interval_ms=args.interval_ms,
        ), ensure_ascii=False))
    else:
        if not args.base_url or not args.output or args.db or args.url or args.key:
            parser.error("smoke requires --base-url and --output only")
        result = run_smoke(args.base_url, args.expected_sha256, args.output)
        print(json.dumps({
            "status": result["status"],
            "passed": sum(row["pass"] for row in result["checks"]),
            "total": len(result["checks"]),
            "separate_processes": result["separate_processes"],
            "https_probes": result["https_probes"],
        }, ensure_ascii=False))
        raise SystemExit(0 if result["status"] == "PASS" else 2)
