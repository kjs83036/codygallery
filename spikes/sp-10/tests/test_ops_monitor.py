from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ops_monitor import AlertLedger, classify_response, validate_monitor_url
from durable_alert_journal import DurableAlertJournal


def test_monitor_url_scope_and_digest_classification():
    validate_monitor_url("https://codygallery-sp10-20261130a.pages.dev/index.html")
    validate_monitor_url("https://deadbeef.codygallery-sp10-20261130a.pages.dev/")
    with pytest.raises(ValueError, match="monitor_url_out_of_scope"):
        validate_monitor_url("https://example.com/index.html")
    with pytest.raises(ValueError, match="monitor_url_out_of_scope"):
        validate_monitor_url("https://not-hex.codygallery-sp10-20261130a.pages.dev/")
    with pytest.raises(ValueError, match="monitor_url_out_of_scope"):
        validate_monitor_url("https://codygallery-sp10-20261130a.pages.dev/index.html?x=1")
    body = b"known"
    import hashlib
    digest = hashlib.sha256(body).hexdigest()
    assert classify_response(200, body, digest)["healthy"] is True
    assert classify_response(503, body, digest)["reason"] == "http_status"
    assert classify_response(200, b"changed", digest)["reason"] == "body_mismatch"


def test_alert_duplicate_and_delivery_failure_retry():
    ledger = AlertLedger(dedup_seconds=3600, retry_seconds=60)
    first = ledger.observe("backend_down", "synthetic", 1000)
    assert first["notify"] is True
    ledger.delivery(first["event_id"], False, 1000)
    assert ledger.observe("backend_down", "synthetic", 1059)["notify"] is False
    assert ledger.observe("backend_down", "synthetic", 1060)["notify"] is True
    ledger.delivery(first["event_id"], True, 1060)
    assert ledger.observe("backend_down", "synthetic", 1200)["notify"] is False


def test_resolve_allows_new_incident_and_rejects_invalid_event():
    ledger = AlertLedger()
    first = ledger.observe("publish_failed", "job-1", 100)
    ledger.delivery(first["event_id"], True, 100)
    ledger.resolve("publish_failed", "job-1", 200)
    assert ledger.observe("publish_failed", "job-1", 201)["notify"] is True
    with pytest.raises(ValueError, match="alert_event_invalid"):
        ledger.observe("unknown", "job-1", 201)


def test_durable_journal_survives_restart_and_reopens_incident(tmp_path):
    path = tmp_path / "monitor.sqlite3"
    first_process = DurableAlertJournal(path)
    initial = first_process.observe("backend_down", "app", 100)
    assert initial["notify"] and initial["reason"] == "new"
    first_process.delivery(initial["event_id"], initial["claim_id"], True, 100)

    second_process = DurableAlertJournal(path)
    assert second_process.observe("backend_down", "app", 3699)["reason"] == "deduplicated"
    next_claim = second_process.observe("backend_down", "app", 3700)
    assert next_claim["notify"] and next_claim["reason"] == "dedup_window_elapsed"
    second_process.resolve("backend_down", "app", 3701)
    renewed = DurableAlertJournal(path).observe("backend_down", "app", 3702)
    assert renewed["event_id"] == initial["event_id"]
    assert renewed["notify"] and renewed["reason"] == "reopened"
    with pytest.raises(ValueError, match="alert_claim_stale"):
        second_process.delivery(next_claim["event_id"], next_claim["claim_id"], True, 3703)
    actions = [row["action"] for row in second_process.history(initial["event_id"])]
    assert actions == [
        "observed", "claimed", "delivery_succeeded", "observed", "observed",
        "claimed", "resolved", "reopened", "observed", "claimed",
    ]
    assert [row["sequence"] for row in second_process.history()] == list(range(1, 11))
    assert second_process.history()[-1]["incident"] == 2


def test_durable_journal_atomic_claim_across_concurrent_workers(tmp_path):
    path = tmp_path / "concurrent.sqlite3"
    DurableAlertJournal(path)
    start = Barrier(8)

    def competing_worker(_):
        worker = DurableAlertJournal(path)
        start.wait(timeout=10)
        return worker.observe("report_created", "report-1", 100)

    with ThreadPoolExecutor(max_workers=8) as pool:
        claims = list(pool.map(competing_worker, range(8)))
    assert sum(item["notify"] for item in claims) == 1
    assert all(item["reason"] in ("new", "inflight") for item in claims)
    assert len({item["claim_id"] for item in claims if item["notify"]}) == 1
    actions = [row["action"] for row in DurableAlertJournal(path).history()]
    assert actions.count("observed") == 8
    assert actions.count("claimed") == 1


def test_durable_journal_crash_lease_retry_and_stale_ack(tmp_path):
    path = tmp_path / "recovery.sqlite3"
    first = DurableAlertJournal(path, dedup_seconds=90, retry_seconds=60, lease_seconds=30)
    claim = first.observe("publish_failed", "job-1", 100)
    recovered = DurableAlertJournal(path, dedup_seconds=90, retry_seconds=60, lease_seconds=30)
    assert recovered.observe("publish_failed", "job-1", 129)["reason"] == "inflight"
    with pytest.raises(ValueError, match="alert_claim_stale"):
        first.delivery(claim["event_id"], claim["claim_id"], True, 130)
    later = recovered.observe("publish_failed", "job-1", 130)
    assert later["notify"] and later["reason"] == "lease_expired"
    with pytest.raises(ValueError, match="alert_claim_stale"):
        first.delivery(claim["event_id"], claim["claim_id"], True, 131)
    recovered.delivery(later["event_id"], later["claim_id"], False, 131)
    assert recovered.observe("publish_failed", "job-1", 190)["reason"] == "retry_backoff"
    retry = recovered.observe("publish_failed", "job-1", 191)
    assert retry["notify"] and retry["reason"] == "retry_due"
    recovered.delivery(retry["event_id"], retry["claim_id"], True, 192)
    assert first.observe("publish_failed", "job-1", 281)["reason"] == "deduplicated"
    assert first.observe("publish_failed", "job-1", 282)["notify"]


def test_durable_journal_rejects_invalid_inputs_without_corrupting_history(tmp_path):
    with pytest.raises(ValueError, match="alert_durable_path_required"):
        DurableAlertJournal(Path(":memory:"))
    for interval in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="alert_interval_invalid"):
            DurableAlertJournal(tmp_path / "bad.sqlite3", lease_seconds=interval)

    worker = DurableAlertJournal(tmp_path / "valid.sqlite3")
    with pytest.raises(ValueError, match="alert_time_invalid"):
        worker.observe("backend_down", "app", -1)
    with pytest.raises(ValueError, match="alert_event_invalid"):
        worker.observe("not-an-event", "app", 100)
    assert worker.history() == []
    claim = worker.observe("backend_down", "app", 100)
    with pytest.raises(ValueError, match="alert_time_regressed"):
        worker.observe("backend_down", "app", 99)
    with pytest.raises(ValueError, match="alert_delivery_invalid"):
        worker.delivery(claim["event_id"], claim["claim_id"], 1, 101)
    with pytest.raises(ValueError, match="alert_time_regressed"):
        worker.delivery(claim["event_id"], claim["claim_id"], True, 99)
    with pytest.raises(ValueError, match="alert_time_regressed"):
        worker.resolve("backend_down", "app", 99)
    with pytest.raises(ValueError, match="alert_claim_stale"):
        worker.delivery(claim["event_id"], "0" * 32, True, 101)
    assert [row["action"] for row in worker.history()] == ["observed", "claimed"]
