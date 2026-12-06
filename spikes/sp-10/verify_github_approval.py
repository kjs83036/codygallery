"""GitHub Actions GET 전용 승인 증거 검사. 배포 권한을 부여하지 않는다."""
from __future__ import annotations

import json
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler
from verify_isolated_route import REPO, BRANCH, REF, ENVIRONMENT, REVIEWER

WORKFLOW = ".github/workflows/sp10-isolated-branch-preflight.yml"
REVIEWER_ID = 26050767
ENVIRONMENT_ID = 29690720327


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def github_reader(token, opener=None):
    """기존 읽기 토큰을 메모리에서만 사용하고 리다이렉트/분할 응답은 거부한다."""
    require(isinstance(token, str) and bool(token), "missing_read_token")
    opener = opener or build_opener(NoRedirect()).open
    def get(path):
        require(path.startswith(f"repos/{REPO}/") and ".." not in path, "unexpected_api_path")
        request = Request(f"https://api.github.com/{path}", method="GET", headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"})
        with opener(request, timeout=15) as response:
            require(response.status == 200 and not response.headers.get("Link"), "incomplete_api_response")
            return json.load(response)
    return get


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify_approval(get, *, run_id, attempt, sha):
    """get은 인증된 GitHub REST GET 응답 전체를 반환하는 신뢰된 호출자다.

    현재 승인 이력 API는 run 단위이며 attempt 필드를 보장하지 않는다.
    따라서 최초 시도만 검사하고 재실행은 별도 시도 결속 증거 없이는 차단한다.
    반환값은 승인 증거만 의미하며 Worker 호출자 인증이나 배포 허가는 아니다.
    """
    require(type(run_id) is int and run_id > 0 and type(attempt) is int and attempt > 0,
            "invalid_run_reference")
    require(isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha), "invalid_sha")
    base = f"repos/{REPO}"
    path = f"{base}/actions/runs/{run_id}"
    def run_check(run):
        require(run.get("id") == run_id and run.get("run_attempt") == attempt and
                run.get("repository", {}).get("full_name") == REPO and
                run.get("head_repository", {}).get("full_name") == REPO and
                run.get("head_branch") == BRANCH and run.get("head_sha") == sha and
                run.get("path") == WORKFLOW and run.get("event") == "push",
                "run_binding_mismatch")
    def head_check():
        head = get(f"{base}/git/ref/heads/{BRANCH}")
        require(head.get("ref") == REF and head.get("object", {}).get("type") == "commit" and
                head["object"].get("sha") == sha, "stale_head")
    run_check(get(path))
    run_check(get(f"{path}/attempts/{attempt}"))
    head_check()
    env_path = f"{base}/environments/{ENVIRONMENT}"
    env = get(env_path)
    env_id = env.get("id")
    require(type(env_id) is int and env_id == ENVIRONMENT_ID and env.get("name") == ENVIRONMENT and
            env.get("can_admins_bypass") is False and env.get("deployment_branch_policy") ==
            {"protected_branches": False, "custom_branch_policies": True}, "environment_policy_mismatch")
    rules = env.get("protection_rules", [])
    require(isinstance(rules, list) and len(rules) == 2 and
            {rule.get("type") for rule in rules} == {"required_reviewers", "branch_policy"}, "environment_rules_mismatch")
    rule = next(rule for rule in rules if rule["type"] == "required_reviewers")
    reviewers = rule.get("reviewers", [])
    require(rule.get("prevent_self_review") is False and len(reviewers) == 1 and
            reviewers[0].get("type") == "User" and reviewers[0].get("reviewer", {}).get("login") == REVIEWER and
            reviewers[0]["reviewer"].get("id") == REVIEWER_ID, "reviewer_policy_mismatch")
    branches = get(f"{env_path}/deployment-branch-policies?per_page=100")
    require(branches.get("total_count") == 1 and len(branches.get("branch_policies", [])) == 1 and
            branches["branch_policies"][0].get("name") == BRANCH and
            branches["branch_policies"][0].get("type") == "branch", "branch_policy_mismatch")
    history = get(f"{path}/approvals")
    require(isinstance(history, list) and len(history) > 0, "approval_history_missing")
    require(attempt == 1, "approval_attempt_unproven")
    # 하나의 명확한 승인만 허용. 다른 환경, 거절, 혼합 이력은 보수적으로 차단한다.
    require(len(history) == 1, "ambiguous_approval_history")
    review = history[0]
    # 최초 시도만 존재하는 run의 이력은 run ID와 최초 시도에 결속된다.
    # 공급자가 시도 필드를 추가로 반환하면 불일치도 거부한다.
    require("run_attempt" not in review or (type(review["run_attempt"]) is int and
            review["run_attempt"] == attempt), "approval_attempt_mismatch")
    require(review.get("state") == "approved" and review.get("user", {}).get("login") == REVIEWER and
            review["user"].get("id") == REVIEWER_ID, "approval_rejected_or_wrong_reviewer")
    environments = review.get("environments", [])
    require(len(environments) == 1 and environments[0].get("name") == ENVIRONMENT and
            environments[0].get("id") == env_id, "approval_environment_mismatch")
    # 조회 사이 재실행/HEAD 전진을 확인한다. API 실패는 예외 그대로 차단한다.
    run_check(get(path))
    head_check()
    return {"status": "PASS_APPROVAL_EVIDENCE_ONLY", "run_id": run_id, "attempt": attempt,
            "sha": sha, "environment": ENVIRONMENT, "reviewer": REVIEWER}
