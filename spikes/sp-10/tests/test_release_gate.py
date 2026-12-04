"""SP-10 합성 CI 영수증·정확한 산출물·안전/스키마 롤백 게이트."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release_gate import (
    ReleaseBlocked, SyntheticReleaseStore, make_artifact,
    make_candidate, validate_candidate,
)


COMMIT_A = "a" * 40
COMMIT_B = "b" * 40
SAFE = "https://example.invalid/allowed"
OTHER = "https://example.invalid/other"
BLOCKED = "https://example.invalid/blocked"


def fixture(entries=None, *, commit=COMMIT_A, safety=7,
            schema_min=1, schema_max=3):
    if entries is None:
        entries = [{"name": "합성 작품", "url": SAFE}]
    files = make_artifact(entries)
    manifest = make_candidate(
        files, commit=commit, safety_sequence=safety,
        schema_min=schema_min, schema_max=schema_max,
    )
    receipt = {
        "run_id": "synthetic-local-run-1",
        "head_sha": commit, "artifact_sha256": manifest["artifact_sha256"],
        "conclusion": "success",
        "checks": {"unit": "success", "security": "success", "safety": "success"},
    }
    return files, manifest, receipt


def promote(root: Path, files, manifest, receipt, *, safety=7,
            commit=COMMIT_A, blocked=frozenset({BLOCKED}),
            schema=2, smoke=True):
    return SyntheticReleaseStore(root).promote(
        files, manifest, receipt, trusted_commit=commit,
        trusted_safety_sequence=safety, blocked_urls=blocked,
        schema_version=schema, smoke_ok=smoke,
    )


def test_exact_ci_run_and_artifact_passes(tmp_path):
    files, manifest, receipt = fixture()
    assert promote(tmp_path, files, manifest, receipt) == manifest
    assert SyntheticReleaseStore(tmp_path).active() == manifest
    assert (tmp_path / "releases" / manifest["artifact_sha256"] / "index.html").read_bytes() == files["index.html"]


@pytest.mark.parametrize("case,expected", [
    ("missing", "required_ci_missing"),
    ("failed", "required_ci_failed"),
    ("skipped", "required_ci_failed"),
    ("pending", "required_ci_failed"),
    ("missing_required", "required_ci_missing"),
    ("extra_check", "required_ci_missing"),
    ("wrong_run_sha", "ci_artifact_not_bound"),
    ("wrong_run_digest", "ci_artifact_not_bound"),
    ("unapproved_branch_head", "untested_commit"),
    ("bad_run_id", "required_ci_failed"),
    ("smoke_failed", "smoke_not_verified"),
    ("smoke_skipped", "smoke_not_verified"),
])
def test_missing_failed_unbound_ci_and_smoke_blocked(case, expected):
    files, manifest, receipt = fixture()
    options = {}
    if case == "missing":
        receipt = {}
    elif case == "failed":
        receipt["conclusion"] = "failure"
    elif case in ("skipped", "pending"):
        receipt["checks"]["safety"] = case
    elif case == "missing_required":
        receipt["checks"].pop("security")
    elif case == "extra_check":
        receipt["checks"]["unexpected"] = "success"
    elif case == "wrong_run_sha":
        receipt["head_sha"] = COMMIT_B
    elif case == "wrong_run_digest":
        receipt["artifact_sha256"] = "0" * 64
    elif case == "unapproved_branch_head":
        options["trusted_commit"] = COMMIT_B
    elif case == "bad_run_id":
        receipt["run_id"] = "../unsafe"
    elif case == "smoke_failed":
        options["smoke_ok"] = False
    elif case == "smoke_skipped":
        options["smoke_ok"] = None
    with pytest.raises(ReleaseBlocked, match=expected):
        validate_candidate(
            files, manifest, receipt,
            trusted_commit=options.get("trusted_commit", COMMIT_A),
            trusted_safety_sequence=7,
            blocked_urls=frozenset({BLOCKED}), schema_version=2,
            smoke_ok=options.get("smoke_ok", True),
        )


@pytest.mark.parametrize("case,expected", [
    ("tamper_index", "artifact_digest_mismatch"),
    ("tamper_catalog", "artifact_digest_mismatch"),
    ("missing_file", "artifact_files_invalid"),
    ("extra_file", "artifact_files_invalid"),
    ("wrong_manifest_digest", "artifact_digest_mismatch"),
    ("old_safety_sequence", "safety_sequence_stale"),
    ("stale_trusted_floor", "safety_sequence_stale"),
    ("unknown_schema", "schema_incompatible"),
    ("bad_manifest", "release_manifest_invalid"),
    ("schema_false", "schema_incompatible"),
    ("safety_false", "safety_sequence_stale"),
])
def test_manifest_integrity_schema_and_safety_fail_closed(case, expected):
    files, manifest, receipt = fixture()
    files, manifest = deepcopy(files), deepcopy(manifest)
    kwargs = {"trusted_commit": COMMIT_A, "trusted_safety_sequence": 7,
              "blocked_urls": frozenset(), "schema_version": 2, "smoke_ok": True}
    if case == "tamper_index":
        files["index.html"] += b"changed"
    elif case == "tamper_catalog":
        files["catalog.json"] += b" "
    elif case == "missing_file":
        files.pop("index.html")
    elif case == "extra_file":
        files["secrets.txt"] = b"bad"
    elif case == "wrong_manifest_digest":
        manifest["artifact_sha256"] = "0" * 64
    elif case == "old_safety_sequence":
        manifest["safety_sequence"] = 6
    elif case == "stale_trusted_floor":
        kwargs["trusted_safety_sequence"] = 8
    elif case == "unknown_schema":
        kwargs["schema_version"] = 4
    elif case == "bad_manifest":
        manifest["new_field"] = "untrusted"
    elif case == "schema_false":
        kwargs["schema_version"] = False
    elif case == "safety_false":
        kwargs["trusted_safety_sequence"] = False
    with pytest.raises(ReleaseBlocked, match=expected):
        validate_candidate(files, manifest, receipt, **kwargs)


def test_direct_old_catalog_reexposure_denied_even_when_ci_passes(tmp_path):
    old, manifest, receipt = fixture(
        [{"name": "차단된 작품", "url": BLOCKED}],
    )
    with pytest.raises(ReleaseBlocked, match="blocked_url_reexposed"):
        promote(tmp_path, old, manifest, receipt)
    assert not (tmp_path / "active.json").exists()


def test_html_and_catalog_must_match_without_unlisted_links():
    files, manifest, receipt = fixture()
    altered = deepcopy(files)
    altered["index.html"] = (
        files["index.html"].replace(
            SAFE.encode("ascii"), BLOCKED.encode("ascii"))
    )
    tampered_manifest = make_candidate(
        altered, commit=COMMIT_A, safety_sequence=7,
        schema_min=1, schema_max=3,
    )
    receipt["artifact_sha256"] = tampered_manifest["artifact_sha256"]
    with pytest.raises(ReleaseBlocked, match="catalog_html_mismatch"):
        validate_candidate(
            altered, tampered_manifest, receipt,
            trusted_commit=COMMIT_A, trusted_safety_sequence=7,
            blocked_urls=frozenset({BLOCKED}),
            schema_version=2, smoke_ok=True,
        )


def test_duplicate_urls_rejected():
    with pytest.raises(ReleaseBlocked, match="catalog_invalid"):
        make_artifact([
            {"name": "하나", "url": SAFE},
            {"name": "둘", "url": SAFE},
        ])


def test_stale_code_rollback_denied_but_active_not_changed(tmp_path):
    files, manifest, receipt = fixture(commit=COMMIT_A, safety=7)
    promote(tmp_path, files, manifest, receipt)
    newer, current, current_ci = fixture(
        [{"name": "새 작품", "url": OTHER}],
        commit=COMMIT_B, safety=8,
    )
    promote(tmp_path, newer, current, current_ci, commit=COMMIT_B,
            safety=8)
    with pytest.raises(ReleaseBlocked, match="safety_rollback"):
        promote(tmp_path, files, manifest, receipt, safety=7)
    assert SyntheticReleaseStore(tmp_path).active() == current


def test_safe_retested_rollback_same_safety_version(tmp_path):
    old_files, old_manifest, old_ci = fixture(
        commit=COMMIT_A, safety=7)
    promote(tmp_path, old_files, old_manifest, old_ci)
    new_files, new_manifest, new_ci = fixture(
        [{"name": "다른 작품", "url": OTHER}],
        commit=COMMIT_B, safety=7,
    )
    promote(tmp_path, new_files, new_manifest, new_ci, commit=COMMIT_B)
    # 이전 코드라 해도 실제 최신 안전 세대를 유지하고 재검증한 경우만 허용.
    reverified = {**old_ci, "run_id": "new-verified-synthetic-rollback"}
    assert promote(tmp_path, old_files, old_manifest, reverified) == old_manifest
    assert SyntheticReleaseStore(tmp_path).active() == old_manifest


def test_schema_incompatible_rollback_preserves_current(tmp_path):
    files, manifest, receipt = fixture(
        commit=COMMIT_B, schema_min=3, schema_max=3)
    promote(tmp_path, files, manifest, receipt, commit=COMMIT_B,
            schema=3)
    old_files, old, old_ci = fixture(
        commit=COMMIT_A, schema_min=1, schema_max=2)
    with pytest.raises(ReleaseBlocked, match="schema_incompatible"):
        promote(tmp_path, old_files, old, old_ci, schema=3)
    assert SyntheticReleaseStore(tmp_path).active() == manifest


def test_changed_safety_blocks_rollback_without_pointer_change(tmp_path):
    good, active, ci = fixture(commit=COMMIT_B)
    promote(tmp_path, good, active, ci, commit=COMMIT_B)
    old, rollback, old_ci = fixture(
        [{"name": "차단됨", "url": BLOCKED}], commit=COMMIT_A)
    with pytest.raises(ReleaseBlocked, match="blocked_url_reexposed"):
        promote(tmp_path, old, rollback, old_ci)
    assert SyntheticReleaseStore(tmp_path).active() == active


def test_missing_or_corrupt_active_fails_closed(tmp_path):
    files, manifest, receipt = fixture()
    promote(tmp_path, files, manifest, receipt)
    (tmp_path / "active.json").write_text("not-json", encoding="utf-8")
    with pytest.raises(ReleaseBlocked, match="active_state_invalid"):
        promote(tmp_path, files, manifest, receipt)


def test_missing_active_with_old_artifacts_refuses_reinitialization(tmp_path):
    files, manifest, receipt = fixture()
    promote(tmp_path, files, manifest, receipt)
    (tmp_path / "active.json").unlink()
    with pytest.raises(ReleaseBlocked, match="active_state_missing"):
        promote(tmp_path, files, manifest, receipt)


def test_tampered_active_artifact_refuses_promotion(tmp_path):
    files, manifest, receipt = fixture()
    promote(tmp_path, files, manifest, receipt)
    (tmp_path / "releases" / manifest["artifact_sha256"] / "index.html").write_bytes(b"broken")
    with pytest.raises(ReleaseBlocked, match="active_artifact_tampered"):
        promote(tmp_path, files, manifest, receipt)


def test_stale_activation_lock_blocks_without_overwriting(tmp_path):
    files, manifest, receipt = fixture()
    (tmp_path / ".activation-lock").mkdir()
    with pytest.raises(ReleaseBlocked, match="activation_lock_unavailable"):
        promote(tmp_path, files, manifest, receipt)
    assert not (tmp_path / "active.json").exists()


def test_repromoting_same_digest_does_not_mutate_existing_artifact(tmp_path):
    files, manifest, receipt = fixture()
    promote(tmp_path, files, manifest, receipt)
    path = tmp_path / "releases" / manifest["artifact_sha256"] / "index.html"
    before = path.read_bytes()
    promote(tmp_path, files, manifest, receipt)
    assert path.read_bytes() == before


@pytest.mark.parametrize("minimum,maximum", [(True, 3), (1, True), (0, 3), (3, 2), ("1", 3)])
def test_invalid_active_schema_bounds_fail_closed(tmp_path, minimum, maximum):
    files, manifest, receipt = fixture()
    promote(tmp_path, files, manifest, receipt)
    pointer = tmp_path / "active.json"
    pointer.write_text(json.dumps({**manifest, "schema_min": minimum, "schema_max": maximum}), encoding="utf-8")
    with pytest.raises(ReleaseBlocked, match="active_state_invalid"):
        SyntheticReleaseStore(tmp_path).active()
    with pytest.raises(ReleaseBlocked, match="active_state_invalid"):
        promote(tmp_path, files, manifest, receipt)
