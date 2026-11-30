"""백업·이미지·최신 안전 기록·보관 경계의 실패 중단 테스트."""

from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safety_manifest import (
    RecoveryBlocked, build_public_candidate, create_manifest, reconcile_sql,
    seven_day_retention, sha256, sign_safety_record, verify_manifest,
    verify_safety_record,
)


SECRET = b"owned-synthetic-hmac-key-for-unit-tests"
BLOCK = sha256(b"https://owned.invalid/blocked")
IMAGES = {"img1.bin": b"synthetic image 1", "img2.bin": b"synthetic image 2"}
ROWS = [
    {"id": 1, "owner_id": 1, "state": "visible",
     "url_digest": sha256(b"https://owned.invalid/ok"), "image": "img1.bin",
     "image_sha256": sha256(IMAGES["img1.bin"])},
    {"id": 2, "owner_id": 1, "state": "visible",
     "url_digest": BLOCK, "image": "img2.bin",
     "image_sha256": sha256(IMAGES["img2.bin"])},
]
EVENTS = [
    {"kind": "hide_work", "work_id": 2},
    {"kind": "delete_work", "work_id": 3},
    {"kind": "delete_owner", "owner_id": 2},
    {"kind": "block_url", "url_digest": BLOCK},
]


def test_manifest_accepts_exact_dump_rows_images():
    manifest = create_manifest(b"pg_dump bytes", ROWS, IMAGES, 100)
    verify_manifest(manifest, b"pg_dump bytes", ROWS, IMAGES)
    assert manifest["generation"] == 100
    assert len(manifest["images"]) == 2


@pytest.mark.parametrize("mutator,code", [
    (lambda m, d, r, i: (m, b"changed", r, i), "backup_dump_mismatch"),
    (lambda m, d, r, i: (m, d, r[:-1], i), "backup_rows_mismatch"),
    (lambda m, d, r, i: (m, d, r, {"img1.bin": i["img1.bin"]}), "image_manifest_mismatch"),
    (lambda m, d, r, i: (m, d, r,
                         {"img1.bin": b"corrupt", "img2.bin": i["img2.bin"]}),
     "image_checksum_mismatch"),
    (lambda m, d, r, i: ({**m, "format": 99}, d, r, i),
     "invalid_manifest_version"),
    (lambda m, d, r, i: ({**m, "untrusted": 1}, d, r, i),
     "invalid_manifest_structure"),
    (lambda m, d, r, i: ({**m, "images": [{"name": "img1.bin"}]},
                         d, r, i), "image_manifest_mismatch"),
    (lambda m, d, r, i: ({**m, "images": [
        {"name": "img1.bin", "bytes": 1, "sha256": "0" * 64},
        {"name": "img2.bin", "bytes": 1, "sha256": "0" * 64},
    ]}, d, r, i), "image_checksum_mismatch"),
])
def test_manifest_corruption_blocks_recovery(mutator, code):
    manifest = create_manifest(b"pg_dump bytes", ROWS, IMAGES, 100)
    values = mutator(manifest, b"pg_dump bytes", ROWS, IMAGES)
    with pytest.raises(RecoveryBlocked, match=code):
        verify_manifest(*values)


def test_missing_referenced_image_or_unsafe_path_blocks_creation():
    with pytest.raises(RecoveryBlocked, match="image_reference_missing"):
        create_manifest(b"data", ROWS, {"img1.bin": b"only one"}, 10)
    with pytest.raises(RecoveryBlocked, match="invalid_image_set"):
        create_manifest(b"data", ROWS, {"../bad.bin": b"image"}, 10)


def test_live_image_race_and_absent_digest_block_backup():
    changed = {**IMAGES, "img1.bin": b"newer image bytes"}
    with pytest.raises(RecoveryBlocked, match="image_reference_digest_mismatch"):
        create_manifest(b"pg_dump bytes", ROWS, changed, 10)
    without_digest = [{key: val for key, val in ROWS[0].items()
                       if key != "image_sha256"}, ROWS[1]]
    with pytest.raises(RecoveryBlocked, match="image_digest_missing"):
        create_manifest(b"pg_dump bytes", without_digest, IMAGES, 10)


def test_signed_latest_record_matches_expected_head():
    record = sign_safety_record(EVENTS, 104, SECRET)
    verify_safety_record(record, SECRET, 104)
    assert record["sequence"] == 104


@pytest.mark.parametrize("mode,code", [
    ("missing", "safety_record_missing"),
    ("stale", "safety_record_stale"),
    ("mutated", "safety_signature_mismatch"),
    ("bad_key", "safety_signature_mismatch"),
    ("extra", "safety_record_extra_fields"),
])
def test_failing_safety_record_prevents_publication(mode, code):
    record = sign_safety_record(EVENTS, 104, SECRET)
    key = SECRET
    required = 104
    if mode == "missing":
        record = None
    elif mode == "stale":
        required = 105
    elif mode == "mutated":
        record["events"] = [{**EVENTS[0], "work_id": 1}, *EVENTS[1:]]
    elif mode == "bad_key":
        key = b"another-synthetic-signing-key-0001"
    elif mode == "extra":
        record["untrusted"] = True
    with pytest.raises(RecoveryBlocked, match=code):
        verify_safety_record(record, key, required)


def test_unsigned_malicious_event_rejected():
    with pytest.raises(RecoveryBlocked, match="invalid_safety_identifier"):
        sign_safety_record([{"kind": "hide_work", "work_id": "1; DROP TABLE works"}],
                           104, SECRET)
    with pytest.raises(RecoveryBlocked, match="invalid_or_duplicate_safety_event"):
        sign_safety_record([EVENTS[0], EVENTS[0]], 104, SECRET)


def restored_rows():
    return [
        deepcopy(ROWS[0]),
        {**deepcopy(ROWS[1]), "state": "hidden"},
        {"id": 5, "owner_id": 1, "state": "hidden",
         "url_digest": BLOCK, "image": "img2.bin"},
    ]


def candidate(rows=None, owners=None, blocked=None, images=None):
    return build_public_candidate(
        restored_rows() if rows is None else rows,
        [1] if owners is None else owners,
        [BLOCK] if blocked is None else blocked,
        100, sign_safety_record(EVENTS, 104, SECRET), SECRET,
        required_safety_sequence=104, last_public_generation=103,
        images=IMAGES if images is None else images,
    )


def test_restore_safety_reconciliation_and_new_public_generation():
    published = candidate()
    assert published == {
        "generation": 105, "safety_sequence": 104,
        "works": [1], "images": ["img1.bin"],
    }
    sql = reconcile_sql(EVENTS)
    assert sql.startswith("BEGIN;\n") and sql.endswith("\nCOMMIT;")
    assert "DELETE FROM owners WHERE id=2;" in sql
    assert "UPDATE works SET state='hidden' WHERE id=2;" in sql
    assert "DELETE FROM works WHERE id=3;" in sql


@pytest.mark.parametrize("change,code", [
    ("hidden_visible", "hidden_work_reexposed"),
    ("deleted_visible", "deleted_work_reexposed"),
    ("owner_present", "deleted_owner_reexposed"),
    ("owner_work", "deleted_owner_reexposed"),
    ("block_missing", "url_block_missing"),
    ("blocked_visible", "unsafe_public_reference"),
    ("missing_image", "unsafe_public_reference"),
])
def test_unsafe_restored_state_never_publishes(change, code):
    rows = restored_rows()
    owners = [1]
    blocked = [BLOCK]
    images = dict(IMAGES)
    if change == "hidden_visible":
        rows[1]["state"] = "visible"
    elif change == "deleted_visible":
        rows.append({**ROWS[0], "id": 3})
    elif change == "owner_present":
        owners.append(2)
    elif change == "owner_work":
        rows.append({**ROWS[0], "id": 4, "owner_id": 2})
    elif change == "block_missing":
        blocked = []
    elif change == "blocked_visible":
        rows[2]["state"] = "visible"
    elif change == "missing_image":
        rows[0]["image"] = "img9.bin"
    with pytest.raises(RecoveryBlocked, match=code):
        candidate(rows, owners, blocked, images)


def test_seven_day_window_includes_today_and_six_previous_days():
    today = date(2026, 11, 30)
    days = [today - timedelta(days=i) for i in range(10)]
    result = seven_day_retention(days, today)
    assert len(result["keep"]) == 7
    assert len(result["expire"]) == 3
    assert result["missing"] == []
    assert (today - timedelta(days=7)).isoformat() in result["expire"]


def test_missing_day_and_future_history_detected():
    today = date(2026, 11, 30)
    result = seven_day_retention([today], today)
    assert len(result["missing"]) == 6
    with pytest.raises(RecoveryBlocked, match="invalid_backup_history"):
        seven_day_retention([today, today], today)
    with pytest.raises(RecoveryBlocked, match="invalid_backup_history"):
        seven_day_retention([today + timedelta(days=1)], today)
