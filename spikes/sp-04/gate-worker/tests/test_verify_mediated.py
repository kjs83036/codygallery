"""실제 정적 shell/DO 매개 API 경로의 fail-closed 원격 검증 회귀."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import verify_mediated as probe


def api_headers(*, generation="5", cache="no-store, max-age=0", content_type="application/json"):
    return {"X-Synthetic-Safety-Generation": generation, "Cache-Control": cache,
            "Content-Type": content_type}


def test_clean_v2_catalog_requires_exact_bytes():
    assert probe.passes("/api/catalog", 200, probe.V2_CATALOG, api_headers())
    assert not probe.passes("/api/catalog", 200, b'{"items":[]}', api_headers())
    assert not probe.passes("/api/catalog", 200, probe.V2_CATALOG + b" ", api_headers())


def test_old_image_must_be_404_with_no_store():
    headers = api_headers(content_type="text/plain; charset=utf-8")
    assert probe.passes("/api/images/card.svg", 404, b"not found", headers)
    assert not probe.passes("/api/images/card.svg", 200, b"not found", headers)


def test_stale_generation_or_missing_no_store_fails():
    assert not probe.passes("/api/catalog", 200, probe.V2_CATALOG,
                            api_headers(generation="3"))
    assert not probe.passes("/api/catalog", 200, probe.V2_CATALOG,
                            api_headers(cache="public, max-age=3600"))


def test_old_marker_in_any_api_response_fails():
    assert not probe.passes("/api/catalog", 200,
                            probe.V2_CATALOG + probe.FORBIDDEN, api_headers())


def test_static_shell_has_no_embedded_api_content():
    html = (Path(__file__).resolve().parents[2] / "safe-shell/public/index.html")
    assert html.exists()
    raw = html.read_bytes()
    assert probe.FORBIDDEN not in raw
    assert b"/api/catalog" not in raw
    assert b"connect-src 'self'" in raw


def test_five_rounds_keep_api_deletion_check(monkeypatch, tmp_path):
    def mocked(path, *, nonce):
        return {"status": 404 if path.endswith(".svg") else 200,
                "passed": True, "path": path, "colo": "SEA"}

    monkeypatch.setattr(probe, "inspect", mocked)
    result = probe.run(tmp_path / "evidence")
    assert result["passed"] == result["total"] == 30
    assert result["status"] == "PASS"


def test_external_unknown_host_or_path_blocked():
    try:
        probe.inspect("/api/unknown")
    except ValueError as exc:
        assert str(exc) == "unapproved_path"
    else:
        raise AssertionError("unapproved path unexpectedly accepted")
