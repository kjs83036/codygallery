"""보호된 GitHub job에서 승인 증거만 읽는다. 외부 공급자 호출/쓰기 없음."""
import json
import os
import subprocess
import sys

from verify_github_approval import github_reader, verify_approval
from verify_isolated_route import ROOT, check_push


def check_context(env, checkout, get):
    sha = env.get("GITHUB_SHA")
    check_push(env.get("GITHUB_EVENT_NAME"), env.get("GITHUB_REPOSITORY"),
               env.get("GITHUB_REF"), sha, checkout)
    if env.get("GITHUB_RUN_ATTEMPT") != "1" or env.get("GITHUB_JOB") != "approval-evidence-only":
        raise ValueError("unexpected_job_context")
    return verify_approval(get, run_id=int(env["GITHUB_RUN_ID"]), attempt=1, sha=sha)


def main():
    try:
        checkout = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result = check_context(os.environ, checkout, github_reader(os.environ.get("GH_TOKEN")))
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        # 외부 응답이나 인증값을 로그에 포함하지 않는다.
        print("BLOCKED_APPROVAL_EVIDENCE:" + type(exc).__name__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
