"""승인 이력 GET 계약의 합성 회귀. 실제 승인 요청은 하지 않는다."""
from copy import deepcopy
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_github_approval import verify_approval, WORKFLOW, REVIEWER_ID, ENVIRONMENT_ID
from verify_isolated_route import REPO, BRANCH, REF, ENVIRONMENT, REVIEWER

SHA = "a" * 40
BASE = f"repos/{REPO}"
RUN = f"{BASE}/actions/runs/123"
HEAD = f"{BASE}/git/ref/heads/{BRANCH}"
ENV = f"{BASE}/environments/{ENVIRONMENT}"
HISTORY = f"{RUN}/approvals"
USER = {"login": REVIEWER, "id": REVIEWER_ID}


def fixture(attempt=1):
    run = {"id": 123, "run_attempt": attempt, "repository": {"full_name": REPO},
           "head_repository": {"full_name": REPO}, "head_branch": BRANCH, "head_sha": SHA,
           "path": WORKFLOW, "event": "push", "actor": USER}
    return {RUN: deepcopy(run), f"{RUN}/attempts/{attempt}": deepcopy(run),
            HEAD: {"ref": REF, "object": {"type": "commit", "sha": SHA}},
            ENV: {"id": ENVIRONMENT_ID, "name": ENVIRONMENT, "can_admins_bypass": False,
                  "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
                  "protection_rules": [{"type": "branch_policy"}, {"type": "required_reviewers",
                      "prevent_self_review": False, "reviewers": [{"type": "User", "reviewer": USER}]}]},
            f"{ENV}/deployment-branch-policies?per_page=100": {"total_count": 1,
                "branch_policies": [{"name": BRANCH, "type": "branch"}]},
            HISTORY: [{"state": "approved", "user": USER, "environments": [{"id": ENVIRONMENT_ID, "name": ENVIRONMENT}]}]}


def verify(data, attempt=1):
    return verify_approval(lambda path: deepcopy(data[path]), run_id=123, attempt=attempt, sha=SHA)


def test_solo_first_attempt_approval():
    assert verify(fixture())["status"] == "PASS_APPROVAL_EVIDENCE_ONLY"


@pytest.mark.parametrize("key,value", [("id", 124), ("run_attempt", 2), ("head_sha", "b"*40),
    ("head_branch", "main"), ("repository", {"full_name": "other/repo"}),
    ("head_repository", {"full_name": "other/fork"}), ("path", ".github/workflows/other.yml"),
    ("event", "workflow_dispatch")])
@pytest.mark.parametrize("endpoint", [RUN, f"{RUN}/attempts/1"])
def test_wrong_run_binding(key, value, endpoint):
    data = fixture(); data[endpoint][key] = value
    with pytest.raises(ValueError, match="run_binding_mismatch"):
        verify(data)


@pytest.mark.parametrize("history", [[], None, [{"state": "rejected", "user": USER}],
    [{"state": "approved", "user": {"login": REVIEWER, "id": 1}, "environments": []}],
    [{"state": "approved", "user": USER, "environments": [{"id": ENVIRONMENT_ID, "name": "other"}]}],
    [{"state": "approved", "user": USER, "environments": [{"id": 999, "name": ENVIRONMENT}]}],
    [{"state": "approved", "user": USER, "environments": []}],
    [{"state": "approved", "user": USER}, {"state": "rejected", "user": USER}]])
def test_invalid_approval(history):
    data = fixture(); data[HISTORY] = history
    with pytest.raises(ValueError):
        verify(data)


def test_rerun_history_has_no_attempt_binding():
    with pytest.raises(ValueError, match="approval_attempt_unproven"):
        verify(fixture(2), 2)


@pytest.mark.parametrize("endpoint", [RUN, f"{RUN}/attempts/1", HEAD, ENV, HISTORY,
    f"{ENV}/deployment-branch-policies?per_page=100"])
def test_incomplete_get(endpoint):
    data = fixture(); del data[endpoint]
    with pytest.raises(KeyError):
        verify(data)


def test_head_advanced_during_read():
    data = fixture(); count = 0
    def get(path):
        nonlocal count
        if path == HEAD:
            count += 1
            if count == 2:
                return {"ref": REF, "object": {"type": "commit", "sha": "b"*40}}
        return deepcopy(data[path])
    with pytest.raises(ValueError, match="stale_head"):
        verify_approval(get, run_id=123, attempt=1, sha=SHA)


def test_admin_bypass_and_wrong_policy():
    for field, value in [("can_admins_bypass", True), ("name", "other"), ("protection_rules", [])]:
        data = fixture(); data[ENV][field] = value
        with pytest.raises(ValueError):
            verify(data)


def test_explicit_wrong_approval_attempt():
    data = fixture(); data[HISTORY][0]["run_attempt"] = 2
    with pytest.raises(ValueError, match="approval_attempt_mismatch"):
        verify(data)


def test_rerun_started_during_read():
    data = fixture(); count = 0
    def get(path):
        nonlocal count
        result = deepcopy(data[path])
        if path == RUN:
            count += 1
            if count == 2:
                result["run_attempt"] = 2
        return result
    with pytest.raises(ValueError, match="run_binding_mismatch"):
        verify_approval(get, run_id=123, attempt=1, sha=SHA)


def test_read_only_transport_and_incomplete_response():
    import io
    from verify_github_approval import github_reader
    class Response(io.BytesIO):
        status = 200
        headers = {}
    def opener(request, timeout):
        assert request.get_method() == "GET"
        assert request.full_url == "https://api.github.com/" + HISTORY
        assert timeout == 15
        return Response(b"[]")
    assert github_reader("fixture", opener)(HISTORY) == []
    with pytest.raises(ValueError, match="unexpected_api_path"):
        github_reader("fixture", opener)("repos/other/repo/actions/runs/123/approvals")
    def paged(request, timeout):
        result = Response(b"[]")
        result.headers = {"Link": "next"}
        return result
    with pytest.raises(ValueError, match="incomplete_api_response"):
        github_reader("fixture", paged)(HISTORY)


def test_exact_environment_id():
    data = fixture(); data[ENV]["id"] = 456
    data[HISTORY][0]["environments"][0]["id"] = 456
    with pytest.raises(ValueError, match="environment_policy_mismatch"):
        verify(data)


def test_protected_job_context_and_missing_approval():
    from check_approval_evidence import check_context
    context = {"GITHUB_EVENT_NAME": "push", "GITHUB_REPOSITORY": REPO,
               "GITHUB_REF": REF, "GITHUB_SHA": SHA, "GITHUB_RUN_ATTEMPT": "1",
               "GITHUB_JOB": "approval-evidence-only", "GITHUB_RUN_ID": "123"}
    data = fixture()
    get = lambda path: deepcopy(data[path])
    assert check_context(context, SHA, get)["status"] == "PASS_APPROVAL_EVIDENCE_ONLY"
    for key, value in [("GITHUB_JOB", "preflight"), ("GITHUB_RUN_ATTEMPT", "2"),
                       ("GITHUB_REPOSITORY", "other/repo"), ("GITHUB_SHA", "b"*40)]:
        with pytest.raises(ValueError):
            check_context(context | {key: value}, SHA, get)
    data[HISTORY] = []
    with pytest.raises(ValueError, match="approval_history_missing"):
        check_context(context, SHA, get)
