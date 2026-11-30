from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ops_monitor import AlertLedger, classify_response, validate_monitor_url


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
