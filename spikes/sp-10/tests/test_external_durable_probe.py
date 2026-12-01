"""SP-10 10-D 외부 GET 감지와 디스크 원장 연계 회귀."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from durable_alert_journal import DurableAlertJournal
import run_external_durable_probe as external


URL = "https://codygallery-sp10-20261130a.pages.dev/"
DIGEST = "a" * 64


def test_incident_restart_suppression_recovery_and_reopening(tmp_path, monkeypatch):
    responses = iter((False, False, True, False, True))

    def synthetic_probe(url, digest, timeout):
        assert url == URL and digest == DIGEST
        healthy = next(responses)
        return {
            "url": url, "healthy": healthy, "status": 200 if healthy else 503,
            "sha256": DIGEST, "reason": "ok" if healthy else "http_status",
        }

    monkeypatch.setattr(external, "probe_external", synthetic_probe)
    database = tmp_path / "monitor.sqlite3"
    first = external.check_once(DurableAlertJournal(database), URL, DIGEST, "canonical", now=100)
    duplicate = external.check_once(DurableAlertJournal(database), URL, DIGEST, "canonical", now=101)
    recovered = external.check_once(DurableAlertJournal(database), URL, DIGEST, "canonical", now=102)
    reopened = external.check_once(DurableAlertJournal(database), URL, DIGEST, "canonical", now=103)
    recovered_again = external.check_once(DurableAlertJournal(database), URL, DIGEST, "canonical", now=104)

    assert first["notify"] and first["reason"] == "new"
    assert first["sink"] == "sqlite_simulated_ack"
    assert not duplicate["notify"] and duplicate["reason"] == "deduplicated"
    assert recovered["transition"] == "recovered"
    assert reopened["notify"] and reopened["reason"] == "reopened"
    assert recovered_again["transition"] == "recovered"
    actions = [row["action"] for row in DurableAlertJournal(database).history()]
    assert actions.count("claimed") == 2
    assert actions.count("delivery_succeeded") == 2
    assert actions.count("resolved") == 2
    assert actions.count("reopened") == 1


def test_bounded_periodic_https_checks_with_separate_disk_ledger(tmp_path, monkeypatch):
    sleep_calls = []
    probe_calls = []

    def healthy_probe(url, digest, timeout):
        probe_calls.append((url, digest, timeout))
        return {"url": url, "healthy": True, "status": 200,
                "sha256": digest, "reason": "ok"}

    monkeypatch.setattr(external, "probe_external", healthy_probe)
    db = tmp_path / "healthy.sqlite3"
    first = external.run_worker(db, URL, DIGEST, "canonical", count=3,
                                interval_ms=200, sleeper=sleep_calls.append)
    second = external.run_worker(db, URL, DIGEST, "canonical", count=1)
    assert len(first["samples"]) == 3 and len(second["samples"]) == 1
    assert sleep_calls == [0.2, 0.2]
    assert len(probe_calls) == 4
    assert all(sample["transition"] == "healthy" for sample in first["samples"])
    assert DurableAlertJournal(db).history() == []


@pytest.mark.parametrize("url,digest,count,interval_ms,error", [
    ("https://example.com/", DIGEST, 1, 200, "monitor_url_out_of_scope"),
    (URL, "bad", 1, 200, "expected_digest_invalid"),
    (URL, DIGEST, 0, 200, "monitor_count_invalid"),
    (URL, DIGEST, 101, 200, "monitor_count_invalid"),
    (URL, DIGEST, 1, -1, "monitor_interval_invalid"),
])
def test_preflight_rejects_invalid_settings_without_creating_db(
    tmp_path, url, digest, count, interval_ms, error,
):
    db = tmp_path / "uncreated.sqlite3"
    with pytest.raises(ValueError, match=error):
        external.run_worker(db, url, digest, "canonical", count=count,
                            interval_ms=interval_ms)
    assert not db.exists()


def test_key_isolated_from_product_alerts_and_rejects_oversized_name():
    assert external._event_key("canonical") == "external-probe-sim:canonical"
    with pytest.raises(ValueError, match="monitor_key_invalid"):
        external._event_key("x" * 100)
