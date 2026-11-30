"""SP-10 합성 CI 아티팩트 생성 시 체크아웃 SHA·내용 결속."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci_candidate import build
from release_gate import _file_digest


def test_candidate_from_checked_out_commit_has_exact_bytes(tmp_path, monkeypatch):
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    monkeypatch.setenv("GITHUB_SHA", sha)
    output = tmp_path / "ci-candidate"
    manifest = build(output)
    assert manifest["commit"] == sha
    assert sorted(p.name for p in output.iterdir()) == [
        "candidate.json", "catalog.json", "index.html",
    ]
    files = {
        name: (output / name).read_bytes()
        for name in ("index.html", "catalog.json")
    }
    assert manifest["artifact_sha256"] == _file_digest(files)
    assert json.loads((output / "candidate.json").read_text(encoding="utf-8")) == manifest
    assert b"https://example.invalid/active" in files["index.html"]
    assert b".env" not in files["index.html"]


def test_wrong_workflow_sha_is_blocked_before_writing(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "0" * 40)
    path = tmp_path / "wrong-head"
    with pytest.raises(RuntimeError, match="checkout_head_differs_from_workflow_sha"):
        build(path)
    assert not path.exists()


def test_existing_output_directory_is_never_overwritten(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    path = tmp_path / "existing"
    path.mkdir()
    marker = path / "do-not-touch"
    marker.write_text("preserve", encoding="utf-8")
    with pytest.raises(FileExistsError, match="candidate_output_must_not_exist"):
        build(path)
    assert marker.read_text(encoding="utf-8") == "preserve"
