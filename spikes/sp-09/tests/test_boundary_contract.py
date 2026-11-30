"""SP-09 저장소 장애 격리와 실제 보관 SQL 경계 회귀."""

from datetime import datetime, timezone
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from boundary_contract import commit_backup, read_backup, retention_cleanup_sql
import boundary_contract
from safety_manifest import RecoveryBlocked, create_manifest, sha256, verify_manifest


IMAGES = {"img1.bin": b"versioned-synthetic-image"}
ROWS = [{
    "id": 1, "owner_id": 1, "state": "visible",
    "url_digest": sha256(b"https://synthetic.invalid/1"),
    "image": "img1.bin", "image_sha256": sha256(IMAGES["img1.bin"]),
}]
DUMP = b"synthetic-pg-archive"


def manifest():
    return create_manifest(DUMP, ROWS, IMAGES, 100)


def test_atomic_bundle_roundtrip_and_cannot_overwrite(tmp_path):
    target = commit_backup(tmp_path, "safe-001", manifest(), DUMP, ROWS, IMAGES)
    stored_manifest, dump, images = read_backup(target)
    verify_manifest(stored_manifest, dump, ROWS, images)
    assert dump == DUMP and images == IMAGES
    with pytest.raises(RecoveryBlocked, match="backup_already_committed"):
        commit_backup(tmp_path, "safe-001", manifest(), DUMP, ROWS, IMAGES)


@pytest.mark.parametrize("fault", ["denied_before_commit", "disk_full_after_image"])
def test_injected_storage_failure_cannot_commit_partial_bundle(tmp_path, fault):
    with pytest.raises(RecoveryBlocked, match="backup_storage_write_failed"):
        commit_backup(tmp_path, "broken", manifest(), DUMP, ROWS, IMAGES,
                      fault=fault)
    assert not (tmp_path / "broken").exists()
    assert list(tmp_path.iterdir()) == []


def test_missing_detached_corrupt_and_denied_storage_blocks_restore(tmp_path):
    target = commit_backup(tmp_path, "snapshot", manifest(), DUMP, ROWS, IMAGES)
    with pytest.raises(RecoveryBlocked, match="backup_storage_access_denied"):
        read_backup(target, denied=True)
    target.rename(tmp_path / "detached")
    with pytest.raises(RecoveryBlocked, match="backup_storage_unavailable"):
        read_backup(target)
    moved = tmp_path / "detached"
    (moved / "images" / "img1.bin").write_bytes(b"altered")
    stored_manifest, dump, images = read_backup(moved)
    with pytest.raises(RecoveryBlocked, match="image_checksum_mismatch"):
        verify_manifest(stored_manifest, dump, ROWS, images)


def test_unavailable_write_root_and_traversal_rejected(tmp_path):
    with pytest.raises(RecoveryBlocked, match="backup_storage_unavailable"):
        commit_backup(tmp_path / "missing", "safe", manifest(), DUMP, ROWS, IMAGES)
    with pytest.raises(RecoveryBlocked, match="invalid_backup_name"):
        commit_backup(tmp_path, "../outside", manifest(), DUMP, ROWS, IMAGES)


@pytest.mark.skipif(os.name != "nt", reason="Windows 디렉터리 검사 잠금에 한정")
def test_windows_transient_publish_lock_retries_and_commits(tmp_path, monkeypatch):
    actual_replace = boundary_contract.os.replace
    called = []

    def unstable_replace(source, destination):
        called.append(destination)
        if len(called) <= 2:
            raise PermissionError(13, "synthetic_lock", None, 5)
        return actual_replace(source, destination)

    monkeypatch.setattr(boundary_contract.os, "replace", unstable_replace)
    commit_backup(tmp_path, "safe", manifest(), DUMP, ROWS, IMAGES)
    assert len(called) == 3
    assert (tmp_path / "safe" / "manifest.json").is_file()


@pytest.mark.skipif(os.name != "nt", reason="Windows 디렉터리 검사 잠금에 한정")
def test_windows_permanent_publish_lock_fails_closed(tmp_path, monkeypatch):
    attempts = []

    def locked_replace(source, destination):
        attempts.append(destination)
        raise PermissionError(13, "synthetic_lock", None, 5)

    monkeypatch.setattr(boundary_contract.os, "replace", locked_replace)
    with pytest.raises(RecoveryBlocked, match="backup_storage_write_failed"):
        commit_backup(tmp_path, "never", manifest(), DUMP, ROWS, IMAGES)
    assert len(attempts) == 4
    assert list(tmp_path.iterdir()) == []


def test_retention_clock_requires_timezone_and_resolved_report_scope():
    with pytest.raises(ValueError, match="utc_clock_required"):
        retention_cleanup_sql(datetime(2026, 11, 30, 12, 30))
    sql = retention_cleanup_sql(datetime(2026, 11, 30, 21, 30,
                                         tzinfo=timezone.utc))
    assert "category='click' AND created_at <" in sql
    assert "category='report' AND status='resolved'" in sql
    assert "INTERVAL '90 days'" in sql
    assert "INTERVAL '1 year'" in sql
    assert sql.startswith("BEGIN;\n") and sql.endswith("\nCOMMIT;")
