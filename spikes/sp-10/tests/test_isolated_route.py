"""격리 브랜치의 무비밀 검사 및 미확정 외부 실행 차단 회귀."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "spikes/sp-10"))
from verify_isolated_route import (BRANCH, REF, REPO, WORKER, PAGES, ENVIRONMENT, REVIEWER, check_push,
                                   check_environment, check_external_fixture)

SHA = "a" * 40
ROUTE = ROOT / "spikes/sp-10/isolated-route"


def test_exact_push_context():
    check_push("push", REPO, REF, SHA, SHA)


@pytest.mark.parametrize("index,value", [(0, "workflow_dispatch"), (0, "pull_request"),
    (1, "other/fork"), (2, "refs/heads/main"), (2, "refs/tags/test"),
    (3, "b" * 40), (3, "bad"), (4, "b" * 40)])
def test_wrong_push_context(index, value):
    args = ["push", REPO, REF, SHA, SHA]
    args[index] = value
    with pytest.raises(ValueError):
        check_push(*args)


def policy():
    return json.loads((ROUTE / "environment.json").read_text(encoding="utf-8"))


def test_environment_contract():
    check_environment(policy())


@pytest.mark.parametrize("key,value", [("name", "sp10-pages-probe"), ("branch", "main"),
    ("required_reviewers", False), ("prevent_self_review", True), ("reviewer", "other-user"), ("allow_admin_bypass", True),
    ("custom_branch_policy", False), ("protected_branches_only", True),
    ("credential_scope", "repository"), ("remote_execution_enabled", True), ("required_reviewers", 1)])
def test_unsafe_environment(key, value):
    source = policy()
    source[key] = value
    with pytest.raises(ValueError):
        check_environment(source)


def evidence():
    return dict.fromkeys(("approved_reviewer", "verified_caller", "existing_isolated_credentials",
        "worker_write_and_cleanup", "pages_write_and_cleanup", "test_discord_only", "exclusive_resources",
        "no_paid_upgrade", "cleanup_verified", "current_head_verified"), True) | {
        "approval_reviewer": REVIEWER, "approval_environment": ENVIRONMENT,
        "approval_sha": SHA, "current_sha": SHA, "approval_run_id": 123,
        "worker": WORKER, "pages": PAGES, "plan": "free", "cron_slots_remaining": 1,
        "worker_requests_remaining": 48, "do_requests_remaining": 48, "do_reads_remaining": 48,
        "do_writes_remaining": 96, "do_storage_bytes_remaining": 65536, "cpu_budget_ms": 10}


def test_even_complete_fixture_never_authorizes_execution():
    assert check_external_fixture(evidence(), expected_sha=SHA) == "BLOCKED_EXTERNAL_VERIFIER_UNCONFIGURED"


@pytest.mark.parametrize("key", list(evidence()))
def test_missing_evidence(key):
    source = evidence()
    del source[key]
    with pytest.raises(ValueError):
        check_external_fixture(source, expected_sha=SHA)


@pytest.mark.parametrize("key,value", [("approved_reviewer", 1), ("approval_reviewer", "other-user"),
    ("approval_environment", "sp10-pages-probe"), ("approval_sha", "b" * 40),
    ("current_sha", "b" * 40), ("approval_run_id", 0), ("approval_run_id", True), ("verified_caller", False),
    ("existing_isolated_credentials", False), ("worker", "cg-sp10-synthetic-cron-probe"),
    ("pages", "codygallery-sp10-20261130a"), ("plan", "paid"), ("cron_slots_remaining", 0),
    ("worker_requests_remaining", 47), ("do_requests_remaining", 47), ("do_reads_remaining", 47),
    ("do_writes_remaining", 95), ("do_storage_bytes_remaining", 65535), ("cpu_budget_ms", 30),
    ("cron_slots_remaining", True), ("cleanup_verified", False)])
def test_unsafe_external_fixture(key, value):
    with pytest.raises(ValueError):
        check_external_fixture(evidence() | {key: value}, expected_sha=SHA)


def test_workflow_is_secretless_and_protected_job_is_inert():
    source = (ROOT / ".github/workflows/sp10-isolated-branch-preflight.yml").read_text(encoding="utf-8")
    assert "branches: [" + BRANCH + "]" in source
    assert "github.event_name == 'push'" in source and REF in source and REPO in source
    preflight, protected = source.split("\n  approval-evidence-only:\n", 1)
    assert "contents: read" in source and "persist-credentials: false" in source
    for forbidden in ("workflow_dispatch", "pull_request", "secrets.", "environment:", "id-token:", "write", "wrangler", "deploy", "self-hosted"):
        assert forbidden not in preflight
    assert "needs: preflight" in protected and "name: sp10-cron-isolated-test" in protected
    assert "secrets." not in source and "id-token:" not in source
    assert "actions: read" in protected and "check_approval_evidence.py" in protected
    template = (ROUTE / "protected-job.yml.template").read_text(encoding="utf-8")
    assert "needs: preflight" in template and "if: ${{ false }}" in template
    assert "name: sp10-cron-isolated-test" in template and "run: exit 2" in template
    assert "secrets." not in template and "write" not in template
    assert not list((ROOT / ".github/workflows").glob("*protected-job*"))
