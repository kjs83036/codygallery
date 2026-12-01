"""실제 예약 실행에 사용할 SQLite 원장과 전송 성공 오인 방지 검증."""

from pathlib import Path
import sqlite3
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from durable_alert_journal import DurableAlertJournal
import run_host_monitor as host


def _probe(healthy: bool):
    return lambda url, digest, timeout: {
        "url": url, "healthy": healthy, "status": 200 if healthy else 503,
        "sha256": digest if healthy else "", "reason": "ok" if healthy else "http_status",
    }


def test_runs_persist_between_independent_calls_and_do_not_fake_ack(tmp_path):
    first = host.run(tmp_path, probe=_probe(False), now=100)
    second = host.run(tmp_path, probe=_probe(False), now=101)
    recovered = host.run(tmp_path, probe=_probe(True), now=102)
    fourth = host.run(tmp_path, probe=_probe(True), now=103)

    assert [r["persistent_runs"] for r in (first, second, recovered, fourth)] == [1, 2, 3, 4]
    assert [r["transition"] for r in (first, second, recovered, fourth)] == [
        "incident", "still_down", "recovered", "healthy",
    ]
    assert first["claim_reason"] == "new"
    assert second["claim_reason"] == "inflight"
    assert all(r["actual_discord_delivery"] == "NOT_RUN" for r in (
        first, second, recovered, fourth,
    ))
    history = DurableAlertJournal(tmp_path / "monitor.sqlite3").history()
    assert "delivery_succeeded" not in [item["action"] for item in history]
    assert [item["action"] for item in history].count("resolved") == 1
    with sqlite3.connect(str(tmp_path / "monitor.sqlite3")) as connection:
        assert connection.execute("SELECT COUNT(*) FROM monitor_runs").fetchone()[0] == 4
    assert len(list((tmp_path / "runs").glob("*.json"))) == 4


def test_changed_fixture_is_recorded_without_external_request(tmp_path):
    fixture = tmp_path / "invalid.html"
    fixture.write_bytes(b"changed")

    def forbidden_probe(*_args, **_kwargs):
        raise AssertionError("unexpected_network")

    failed = host.run(tmp_path, probe=forbidden_probe, now=100, fixture_path=fixture)
    assert failed["status"] == "FAIL"
    assert failed["response"]["reason"] == "repository_fixture_digest_changed"
    assert failed["persistent_runs"] == 1


def test_failure_lease_expiry_keeps_delivery_unacknowledged(tmp_path):
    first = host.run(tmp_path, probe=_probe(False), now=100)
    later = host.run(tmp_path, probe=_probe(False), now=131)
    assert first["claim_reason"] == "new"
    assert later["claim_reason"] == "lease_expired"
    assert "delivery_succeeded" not in [
        item["action"] for item in DurableAlertJournal(tmp_path / "monitor.sqlite3").history()
    ]
