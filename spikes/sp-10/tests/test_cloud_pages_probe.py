import csv
from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud_pages_probe import run


def test_probe_rejects_non_sp10_project_before_network_or_file_read(tmp_path):
    with pytest.raises(ValueError, match="invalid_probe_scope"):
        run("codygallery-sp01", [], tmp_path / "missing", tmp_path / "out", 1)


def test_probe_rejects_invalid_deployment_id_before_file_read(tmp_path):
    with pytest.raises(ValueError, match="invalid_deployment_id"):
        run("codygallery-sp10-20261130a", ["not-an-id"],
            tmp_path / "missing", tmp_path / "out", 1)


def test_probe_rejects_repeat_boundary_before_file_read(tmp_path):
    with pytest.raises(ValueError, match="invalid_probe_scope"):
        run("codygallery-sp10-20261130a", [], tmp_path / "missing", tmp_path / "out", 21)


def test_history_gate_requires_explicit_old_deployment(tmp_path):
    with pytest.raises(ValueError, match="historical_deployment_required"):
        run("codygallery-sp10-20261130a", [], tmp_path / "missing", tmp_path / "out", 1,
            expect_history_removed=True)


def probe_fixture(tmp_path, monkeypatch, *, historical_status=404, historical_body=b"gone",
                  historical_error=False):
    expected = tmp_path / "expected"
    expected.mkdir()
    (expected / "index.html").write_bytes(b"current HTML")
    (expected / "catalog.json").write_bytes(b"[]")

    def fake_open(request, timeout):
        url = request.full_url
        if url.startswith("https://codygallery-sp10-20261130a.pages.dev/"):
            name = url.rsplit("/", 1)[-1] or "index.html"
            body = (expected / name).read_bytes()
            response = BytesIO(body)
            response.status = 200
            return response
        if historical_error:
            raise URLError("unreachable")
        if historical_status != 200:
            raise HTTPError(url, historical_status, "test", {}, BytesIO(historical_body))
        name = url.rsplit("/", 1)[-1] or "index.html"
        response = BytesIO(
            (expected / name).read_bytes() if historical_body is None else historical_body,
        )
        response.status = 200
        return response

    monkeypatch.setattr(
        "cloud_pages_probe.build_opener", lambda *_args: SimpleNamespace(open=fake_open),
    )
    return expected


@pytest.mark.parametrize("status", [404, 410])
def test_history_gate_accepts_verified_removal_and_current_bytes(tmp_path, monkeypatch, status):
    expected = probe_fixture(tmp_path, monkeypatch, historical_status=status)
    result = run("codygallery-sp10-20261130a", ["1c5eac80"], expected,
                 tmp_path / "result", 2, expect_history_removed=True)
    assert (result["status"], result["passed"], result["total"], result["mode"]) == (
        "PASS", 8, 8, "history_removed",
    )
    with (tmp_path / "result" / "responses.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len([r for r in rows if r["expected"] == "removed" and r["pass"] == "True"]) == 4


@pytest.mark.parametrize("status,body,error", [
    (200, b"old content", False),
    (302, b"redirect", False),
    (503, b"unavailable", False),
    (404, b"https://example.invalid/blocked", False),
    (404, b"x" * (1024 * 1024 + 1), False),
    (404, b"", True),
])
def test_history_gate_fails_closed_for_live_redirect_error_or_leak(
        tmp_path, monkeypatch, status, body, error):
    expected = probe_fixture(
        tmp_path, monkeypatch, historical_status=status,
        historical_body=body, historical_error=error,
    )
    result = run("codygallery-sp10-20261130a", ["1c5eac80"], expected,
                 tmp_path / "result", 1, expect_history_removed=True)
    assert (result["status"], result["passed"], result["total"]) == ("FAIL", 2, 4)


def test_exact_bytes_mode_preserves_original_probe_behavior(tmp_path, monkeypatch):
    expected = probe_fixture(tmp_path, monkeypatch, historical_status=200,
                             historical_body=None)
    result = run("codygallery-sp10-20261130a", ["1c5eac80"], expected,
                 tmp_path / "result", 1)
    assert (result["mode"], result["status"], result["passed"]) == (
        "exact_bytes", "PASS", 4,
    )


def test_exact_bytes_mode_rejects_history_mismatch(tmp_path, monkeypatch):
    expected = probe_fixture(tmp_path, monkeypatch, historical_status=200,
                             historical_body=b"current HTML")
    result = run("codygallery-sp10-20261130a", ["1c5eac80"], expected,
                 tmp_path / "result", 1)
    assert result["mode"] == "exact_bytes"
    assert result["status"] == "FAIL"  # catalog.json까지 정확히 같아야 성공
