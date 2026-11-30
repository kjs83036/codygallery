"""SP-10 공급자 배포 전 GitHub run 및 합성 아티팩트 신뢰 경계."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ci_candidate import build
from verify_pages_ci import (
    validate_current_main, validate_run, verify_candidate, verify_public,
)


SHA = "a" * 40
REPO = "kjs83036/codygallery"
RUN_ID = "12345"


def run_fixture():
    run = {
        "id": int(RUN_ID),
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "head_branch": "main",
        "head_sha": SHA,
        "event": "push",
        "status": "completed",
        "conclusion": "success",
        "path": ".github/workflows/sp10-synthetic-ci.yml",
        "run_attempt": 2,
    }
    jobs = [
        {"name": name, "status": "completed", "conclusion": "success", "run_attempt": 2}
        for name in ("필수 합성 테스트", "합성 후보 생성 (배포하지 않음)")
    ]
    return run, jobs


def test_verified_protected_main_ci_run_yields_exact_artifact():
    run, jobs = run_fixture()
    assert validate_run(
        run, jobs, repo=REPO, run_id=RUN_ID, sha=SHA,
    ) == "sp10-synthetic-candidate-12345-2"


@pytest.mark.parametrize("run_field,value", [
    ("head_branch", "feat/other"),
    ("head_sha", "b" * 40),
    ("event", "pull_request"),
    ("conclusion", "failure"),
    ("path", ".github/workflows/malicious.yml"),
    ("run_attempt", 0),
    ("head_repository", {"full_name": "other/fork"}),
])
def test_untrusted_ci_run_rejected(run_field, value):
    run, jobs = run_fixture()
    run[run_field] = value
    with pytest.raises(ValueError):
        validate_run(run, jobs, repo=REPO, run_id=RUN_ID, sha=SHA)


def test_required_job_failure_duplicate_or_wrong_attempt_rejected():
    for change in ("failed", "duplicate", "wrong_attempt"):
        run, jobs = run_fixture()
        if change == "failed":
            jobs[1]["conclusion"] = "failure"
        elif change == "duplicate":
            jobs.append(deepcopy(jobs[0]))
        else:
            jobs[0]["run_attempt"] = 1
        with pytest.raises(ValueError, match="required_jobs_not_successful"):
            validate_run(run, jobs, repo=REPO, run_id=RUN_ID, sha=SHA)


def test_approved_environment_rejects_stale_main_before_provider_upload():
    ref = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": SHA}}
    validate_current_main(ref, sha=SHA)
    for changed in (
        {"ref": "refs/heads/feature", "object": {"type": "commit", "sha": SHA}},
        {"ref": "refs/heads/main", "object": {"type": "commit", "sha": "b" * 40}},
        {"ref": "refs/heads/main", "object": {"type": "tag", "sha": SHA}},
        {"ref": "refs/heads/main", "object": {}},
    ):
        with pytest.raises(ValueError, match="stale_main_head"):
            validate_current_main(changed, sha=SHA)


def test_artifact_hash_and_source_are_rechecked_before_staging(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "ci_candidate.subprocess.run",
        lambda *_args, **_kwargs: type("Completed", (), {"stdout": SHA})(),
    )
    monkeypatch.setenv("GITHUB_SHA", SHA)
    candidate = tmp_path / "candidate"
    build(candidate)
    verify_candidate(candidate, sha=SHA)
    staged = tmp_path / "public"
    staged.mkdir()
    for name in ("index.html", "catalog.json"):
        (staged / name).write_bytes((candidate / name).read_bytes())
    verify_public(staged)
    (staged / "index.html").write_bytes(b"unverified")
    with pytest.raises(ValueError, match="unverified_public_bytes"):
        verify_public(staged)


def test_changed_manifest_and_extra_file_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "ci_candidate.subprocess.run",
        lambda *_args, **_kwargs: type("Completed", (), {"stdout": SHA})(),
    )
    monkeypatch.setenv("GITHUB_SHA", SHA)
    candidate = tmp_path / "candidate"
    build(candidate)
    manifest_path = candidate / "candidate.json"
    original = manifest_path.read_bytes()
    manifest = json.loads(original)
    manifest["commit"] = "b" * 40
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="candidate_manifest_mismatch"):
        verify_candidate(candidate, sha=SHA)
    manifest_path.write_bytes(original)
    (candidate / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected_candidate_files"):
        verify_candidate(candidate, sha=SHA)


def test_provider_credential_is_only_consumed_after_verified_main_and_environment():
    workflow = (
        Path(__file__).resolve().parents[3]
        / ".github" / "workflows" / "sp10-pages-gated-deploy.yml"
    ).read_text(encoding="utf-8")
    before, after = workflow.split("\n  deploy:\n", 1)
    assert "workflow_dispatch:" in before
    assert "  push:" not in before
    assert "  pull_request:" not in before
    assert "if: github.ref == 'refs/heads/main'" in before
    assert "if: github.ref == 'refs/heads/main'" in after
    assert "cloudflare/wrangler-action@v4" not in before
    assert "secrets.SP10_CLOUDFLARE" not in before
    assert "needs: preflight" in after
    assert "name: sp10-pages-probe" in after
    assert after.index("verify_pages_ci.py current-main") < after.index("cloudflare/wrangler-action@v4")
    assert "pages deploy sp10-verified --project-name=codygallery-sp10-20261130a --branch=main" in after
    assert "contents: write" not in workflow
    assert "id-token: write" not in workflow
