"""필수 CI가 통과한 체크아웃으로 합성 정적 배포 후보만 만든다.

GitHub Actions 성공 확인/서명 영수증을 발급하는 코드가 아니다.
최종 배포 승인이나 실제 provider deploy 명령은 포함하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from release_gate import make_artifact, make_candidate


def build(output: Path) -> dict:
    if output.exists():
        raise FileExistsError("candidate_output_must_not_exist")
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True, timeout=10,
    ).stdout.strip()
    expected = os.environ.get("GITHUB_SHA")
    if expected is not None and expected != sha:
        raise RuntimeError("checkout_head_differs_from_workflow_sha")
    files = make_artifact([
        {"name": "합성 안전 작품", "url": "https://example.invalid/active"},
    ])
    manifest = make_candidate(
        files, commit=sha, safety_sequence=11,
        schema_min=2, schema_max=3,
    )
    output.mkdir(parents=True)
    for name, content in files.items():
        (output / name).write_bytes(content)
    (output / "candidate.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    candidate = build(args.output)
    print(json.dumps({
        "scope": "synthetic_ci_candidate_not_deployed",
        "commit": candidate["commit"],
        "artifact_sha256": candidate["artifact_sha256"],
    }))
