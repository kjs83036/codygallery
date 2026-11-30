"""일일 합성 백업의 기간·중복 실행·누락 경고·손상 차단 검증."""

from datetime import date, timedelta
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from daily_automation import create_store, monitor, run_daily
from safety_manifest import RecoveryBlocked


def test_daily_seven_days_with_actual_cleanup_and_idempotence(tmp_path):
    store = tmp_path / "owned"
    create_store(store)
    start = date(2026, 11, 21)
    for n in range(10):
        result = run_daily(store, start + timedelta(days=n))
        assert result["status"] == "PASS"
        assert len(result["retained_days"]) == min(n + 1, 7)
    result = monitor(store, start + timedelta(days=9))
    assert len(result["retained_days"]) == 7
    assert result["missing_days"] == []
    assert result["expired_days"] == []
    assert len(list(store.glob("sp09-day-*"))) == 7
    repeated = run_daily(store, start + timedelta(days=9))
    assert repeated["action"] == "ALREADY_VERIFIED"
    assert repeated["removed_expired"] == []


def test_missing_day_detects_alert(tmp_path):
    store = tmp_path / "owned"
    create_store(store)
    today = date(2026, 11, 30)
    for offset in [6, 5, 4, 2, 1, 0]:
        run_daily(store, today - timedelta(days=offset))
    result = monitor(store, today)
    assert result["alerts"] == ["DAILY_BACKUP_MISSING"]
    assert result["missing_days"] == [(today - timedelta(days=3)).isoformat()]


@pytest.mark.parametrize("fault", ["denied_before_commit", "disk_full_after_image"])
def test_failed_backup_never_removes_last_good(tmp_path, fault):
    store = tmp_path / "owned"
    create_store(store)
    yesterday = date(2026, 11, 29)
    run_daily(store, yesterday)
    with pytest.raises(RecoveryBlocked, match="backup_storage_write_failed"):
        run_daily(store, yesterday + timedelta(days=1), fault=fault)
    assert (store / "sp09-day-20261129").exists()
    assert not (store / "sp09-day-20261130").exists()
    assert sorted(p.name for p in store.iterdir()) == [
        ".sp09-synthetic-store", "sp09-day-20261129"]


def test_lock_and_corrupt_bundle_fail_closed(tmp_path):
    store = tmp_path / "owned"
    create_store(store)
    day = date(2026, 11, 30)
    (store / ".sp09-lock").write_text("other-job", encoding="utf-8")
    with pytest.raises(RecoveryBlocked, match="backup_job_already_running"):
        run_daily(store, day)
    assert (store / ".sp09-lock").read_text(encoding="utf-8") == "other-job"
    (store / ".sp09-lock").unlink()
    run_daily(store, day)
    (store / "sp09-day-20261130" / "database.dump").write_bytes(b"corruption")
    with pytest.raises(RecoveryBlocked):
        run_daily(store, day)


def test_unowned_or_unexpected_entry_rejected(tmp_path):
    with pytest.raises(RecoveryBlocked, match="not_owned_synthetic_store"):
        run_daily(tmp_path, date(2026, 11, 30))
    store = tmp_path / "owned"
    create_store(store)
    (store / "unrelated.txt").write_text("not a backup", encoding="utf-8")
    with pytest.raises(RecoveryBlocked, match="unexpected_storage_entry"):
        run_daily(store, date(2026, 11, 30))


def test_future_history_rejected_before_mutation(tmp_path):
    store = tmp_path / "owned"
    create_store(store)
    future = date(2026, 12, 1)
    run_daily(store, future)
    with pytest.raises(RecoveryBlocked, match="backup_history_from_future"):
        run_daily(store, future - timedelta(days=1))
