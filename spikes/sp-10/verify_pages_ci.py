"""SP-10 전용 Cloudflare 실험 배포의 GitHub CI 출처와 합성 바이트를 확인한다."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

from release_gate import make_artifact, make_candidate


REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
RUN_ID = re.compile(r"[0-9]{1,20}\Z")
WORKFLOW_PATH = ".github/workflows/sp10-synthetic-ci.yml"
REQUIRED_JOBS = frozenset({"필수 합성 테스트", "합성 후보 생성 (배포하지 않음)"})
EXPECTED_ENTRIES = [{"name": "합성 안전 작품", "url": "https://example.invalid/active"}]
PUBLIC_FILES = ("index.html", "catalog.json")


def github_get(*, repo: str, path: str, token: str) -> dict:
    request = Request(
        f"https://api.github.com/repos/{repo}/{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def validate_current_main(ref: dict, *, sha: str) -> None:
    """승인 대기 중 main이 전진했다면 과거 후보 배포를 중단한다."""
    if (not SHA.fullmatch(sha)
            or ref.get("ref") != "refs/heads/main"
            or ref.get("object", {}).get("type") != "commit"
            or ref["object"].get("sha") != sha):
        raise ValueError("stale_main_head")


def check_current_main(*, repo: str, sha: str, token: str) -> None:
    if not REPO.fullmatch(repo) or not SHA.fullmatch(sha):
        raise ValueError("invalid_main_reference")
    if not token:
        raise ValueError("missing_github_token")
    ref = github_get(repo=repo, path="git/ref/heads/main", token=token)
    validate_current_main(ref, sha=sha)


def validate_run(run: dict, jobs: list[dict], *, repo: str, run_id: str, sha: str) -> str:
    """원격 서버의 CI run과 필수 job을 동일 보호 브랜치 HEAD에 결속한다."""
    if (run.get("id") != int(run_id)
            or run.get("repository", {}).get("full_name") != repo
            or run.get("head_repository", {}).get("full_name") != repo
            or run.get("head_branch") != "main"
            or run.get("head_sha") != sha
            or run.get("event") != "push"
            or run.get("status") != "completed"
            or run.get("conclusion") != "success"
            or run.get("path", "").split("@", 1)[0] != WORKFLOW_PATH):
        raise ValueError("untrusted_ci_run")
    attempt = run.get("run_attempt")
    if type(attempt) is not int or attempt < 1:
        raise ValueError("invalid_run_attempt")
    matches = [job for job in jobs if job.get("name") in REQUIRED_JOBS]
    if (len(matches) != 2
            or {job["name"] for job in matches} != REQUIRED_JOBS
            or any(job.get("status") != "completed"
                   or job.get("conclusion") != "success"
                   or job.get("run_attempt") != attempt for job in matches)):
        raise ValueError("required_jobs_not_successful")
    return f"sp10-synthetic-candidate-{run_id}-{attempt}"


def check_run(*, repo: str, run_id: str, sha: str, token: str) -> str:
    if not REPO.fullmatch(repo) or not RUN_ID.fullmatch(run_id) or not SHA.fullmatch(sha):
        raise ValueError("invalid_ci_reference")
    if not token:
        raise ValueError("missing_github_token")

    run = github_get(repo=repo, path=f"actions/runs/{run_id}", token=token)
    jobs = []
    page = 1
    while True:
        chunk = github_get(
            repo=repo, path=f"actions/runs/{run_id}/jobs?per_page=100&page={page}",
            token=token,
        )
        jobs.extend(chunk["jobs"])
        if len(jobs) >= chunk["total_count"]:
            break
        if page >= 10:
            raise ValueError("too_many_ci_jobs")
        page += 1
    return validate_run(run, jobs, repo=repo, run_id=run_id, sha=sha)


def verify_candidate(root: Path, *, sha: str) -> None:
    if not SHA.fullmatch(sha):
        raise ValueError("invalid_sha")
    if (not root.is_dir()
            or {p.name for p in root.iterdir()} != set(PUBLIC_FILES) | {"candidate.json"}
            or any(not (root / name).is_file() or (root / name).is_symlink()
                   for name in (*PUBLIC_FILES, "candidate.json"))):
        raise ValueError("unexpected_candidate_files")
    expected = make_artifact(EXPECTED_ENTRIES)
    if any((root / name).read_bytes() != expected[name] for name in PUBLIC_FILES):
        raise ValueError("candidate_bytes_do_not_match_source")
    manifest = json.loads((root / "candidate.json").read_text(encoding="utf-8"))
    if manifest != make_candidate(
        expected, commit=sha, safety_sequence=11, schema_min=2, schema_max=3,
    ):
        raise ValueError("candidate_manifest_mismatch")


def verify_public(root: Path) -> None:
    if (not root.is_dir()
            or {p.name for p in root.iterdir()} != set(PUBLIC_FILES)
            or any(not (root / name).is_file() or (root / name).is_symlink()
                   for name in PUBLIC_FILES)):
        raise ValueError("unexpected_public_files")
    expected = make_artifact(EXPECTED_ENTRIES)
    if any((root / name).read_bytes() != expected[name] for name in PUBLIC_FILES):
        raise ValueError("unverified_public_bytes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("check-run")
    run_parser.add_argument("--repo", required=True)
    run_parser.add_argument("--run-id", required=True)
    run_parser.add_argument("--sha", required=True)
    main_parser = sub.add_parser("current-main")
    main_parser.add_argument("--repo", required=True)
    main_parser.add_argument("--sha", required=True)
    candidate_parser = sub.add_parser("candidate")
    candidate_parser.add_argument("--dir", type=Path, required=True)
    candidate_parser.add_argument("--sha", required=True)
    public_parser = sub.add_parser("public")
    public_parser.add_argument("--dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "check-run":
        name = check_run(
            repo=args.repo, run_id=args.run_id, sha=args.sha,
            token=os.environ.get("GH_TOKEN", ""),
        )
        output = os.environ.get("GITHUB_OUTPUT")
        if not output:
            raise ValueError("github_output_unavailable")
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"artifact_name={name}\n")
        print("CI run, SHA, 필수 작업 및 artifact 이름 검증 PASS")
    elif args.command == "current-main":
        check_current_main(
            repo=args.repo, sha=args.sha, token=os.environ.get("GH_TOKEN", ""),
        )
        print("배포 직전 보호 main HEAD 검증 PASS")
    elif args.command == "candidate":
        verify_candidate(args.dir, sha=args.sha)
        print("CI 합성 후보 바이트·manifest 검증 PASS")
    else:
        verify_public(args.dir)
        print("배포 대상 공개 파일 검증 PASS")


if __name__ == "__main__":
    main()
