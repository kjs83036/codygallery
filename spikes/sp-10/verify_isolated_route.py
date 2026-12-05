"""10-D 격리 push 사전 검사와 외부 실행의 기본 차단 계약 (네트워크 없음)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REPO = "kjs83036/codygallery"
BRANCH = "fix/sp10-private-monitor-admin-20261205"
REF = f"refs/heads/{BRANCH}"
ENVIRONMENT = "sp10-cron-isolated-test"
REVIEWER = "kjs83036"
WORKER = "cg-sp10-cron-isolated-test"
PAGES = "cg-sp10-cron-isolated-test"


def check_push(event, repo, ref, sha, checkout):
    if (event, repo, ref) != ("push", REPO, REF):
        raise ValueError("untrusted_push_context")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha) or sha != checkout:
        raise ValueError("checkout_sha_mismatch")


def check_environment(policy):
    expected = {
        "name": ENVIRONMENT, "repository": REPO, "branch": BRANCH,
        "required_reviewers": True, "reviewer": REVIEWER, "prevent_self_review": False,
        "allow_admin_bypass": False, "custom_branch_policy": True,
        "protected_branches_only": False,
        "credential_scope": "environment-only-existing-isolated",
        "remote_execution_enabled": False,
    }
    if not isinstance(policy, dict) or set(policy) != set(expected) or any(
        type(policy[key]) is not type(value) or policy[key] != value for key, value in expected.items()
    ):
        raise ValueError("unsafe_environment_contract")


def check_external_fixture(evidence, *, expected_sha):
    """합성 증거의 필요조건 검사. 실제 권한이나 인증을 증명하지 않는다."""
    if not isinstance(evidence, dict):
        raise ValueError("external_evidence_missing")
    if not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", expected_sha):
        raise ValueError("invalid_expected_sha")
    if (evidence.get("approval_reviewer") != REVIEWER or
            evidence.get("approval_environment") != ENVIRONMENT or
            evidence.get("approval_sha") != expected_sha or
            evidence.get("current_sha") != expected_sha or
            type(evidence.get("approval_run_id")) is not int or evidence["approval_run_id"] < 1):
        raise ValueError("approval_binding_mismatch")
    for key in ("approved_reviewer", "verified_caller", "existing_isolated_credentials",
                "worker_write_and_cleanup", "pages_write_and_cleanup", "test_discord_only",
                "exclusive_resources", "no_paid_upgrade", "cleanup_verified", "current_head_verified"):
        if evidence.get(key) is not True:
            raise ValueError(f"missing_{key}")
    if evidence.get("worker") != WORKER or evidence.get("pages") != PAGES:
        raise ValueError("wrong_isolated_target")
    if evidence.get("plan") != "free":
        raise ValueError("free_plan_required")
    # 실험 예산: 최소 Cron 슬롯 하나와 48회/일 실행, DO 접근 예산을 확보한다.
    for key, minimum in (("cron_slots_remaining", 1), ("worker_requests_remaining", 48),
                         ("do_requests_remaining", 48), ("do_reads_remaining", 48),
                         ("do_writes_remaining", 96), ("do_storage_bytes_remaining", 65536)):
        value = evidence.get(key)
        if type(value) is not int or value < minimum:
            raise ValueError(f"insufficient_{key}")
    if evidence.get("cpu_budget_ms") != 10 or type(evidence.get("cpu_budget_ms")) is not int:
        raise ValueError("free_cpu_budget_unverified")
    # 실제 공급자 증거 검증기가 없으므로 모든 합성 조건이 맞아도 실행 금지.
    return "BLOCKED_EXTERNAL_VERIFIER_UNCONFIGURED"


def main():
    if sys.argv[1:] != ["preflight"]:
        raise SystemExit(2)
    checkout = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    check_push(os.environ.get("GITHUB_EVENT_NAME"), os.environ.get("GITHUB_REPOSITORY"),
               os.environ.get("GITHUB_REF"), os.environ.get("GITHUB_SHA"), checkout)
    check_environment(json.loads((ROOT / "spikes/sp-10/isolated-route/environment.json").read_text(encoding="utf-8")))
    print("PASS_LOCAL_PREFLIGHT_CONTRACT; BLOCKED_EXTERNAL_VERIFIER_UNCONFIGURED")


if __name__ == "__main__":
    main()
