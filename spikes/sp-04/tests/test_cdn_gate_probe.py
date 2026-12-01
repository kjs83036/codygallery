"""Cloudflare 전용 삭제 시험 전에 안전한 인벤토리·판정기를 단위 검증한다."""

import importlib.util
from pathlib import Path
import pytest


spec = importlib.util.spec_from_file_location(
    "cdn_gate_probe", Path(__file__).resolve().parents[1] / "cdn_gate_probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
PROJECT = "codygallery-sp04-test123"


def inventory(urls):
    return {"project": PROJECT, "urls": urls}


def response(status, body):
    return {"status": status, "body": body}


def test_fixture_versions_have_expected_marker():
    root = Path(__file__).resolve().parents[1] / "fixtures"
    for part in ("gallery/index.html", "catalog.json", "images/card.svg"):
        assert probe.MARKER in (root / "v1" / part).read_bytes()
        assert probe.MARKER not in (root / "v2" / part).read_bytes()
    assert probe.DESTINATION in (root / "v1" / "sitemap.xml").read_bytes()
    assert probe.DESTINATION not in (root / "v2" / "sitemap.xml").read_bytes()


@pytest.mark.parametrize("host", [
    "https://codygallery-sp01.pages.dev",
    "https://deployed.codygallery-sp01.pages.dev",
    "https://unrelated.pages.dev",
    "http://codygallery-sp04-test123.pages.dev",
    "https://example.com",
    "https://codygallery-sp04-test123.pages.dev.evil.net",
    "https://codygallery-sp04-test123.pages.dev/unauthorized",
    "https://codygallery-sp04-test123.pages.dev?token=abc",
    "https://a.b.codygallery-sp04-test123.pages.dev",
])
def test_prevent_non_fixture_remote_queries(host):
    with pytest.raises(ValueError):
        probe.validate_inventory(inventory({"old_deploy": host}))


def test_allow_exact_scratch_project_urls():
    project, routes = probe.validate_inventory(inventory({
        "canonical": "https://codygallery-sp04-test123.pages.dev",
        "old_deploy": "https://abc123.codygallery-sp04-test123.pages.dev",
        "preview_alias": "https://development.codygallery-sp04-test123.pages.dev",
    }))
    assert project == PROJECT
    assert len(routes) == 3


def test_removed_requires_gone_not_just_safe_content():
    assert probe.check_response("old_deploy", "removed", "/gallery/", response(404, b""))[0]
    assert not probe.check_response("old_deploy", "removed", "/gallery/", response(200, b"safe"))[0]
    assert not probe.check_response("old_deploy", "removed", "/gallery/", response(503, b""))[0]


def test_safe_rejects_deleted_marker_and_original_url():
    assert not probe.check_response("canonical", "safe", "/gallery/", response(200, probe.MARKER))[0]
    assert not probe.check_response("canonical", "safe", "/catalog.json", response(200, probe.DESTINATION))[0]
    assert probe.check_response("canonical", "safe", "/gallery/",
                                response(200, probe.EXPECTED_BODIES["v2"]["/gallery/"]))[0]


def test_safe_rejects_unrelated_html_200_fallback():
    assert not probe.check_response("canonical", "safe", "/images/card.svg",
                                    response(200, b"<html>safe page</html>"))[0]
    assert not probe.check_response("canonical", "safe", "/catalog.json",
                                    response(200, b"<html>safe page</html>"))[0]


def test_exposed_validates_sitemap_separately():
    assert probe.check_response("old_deploy", "exposed", "/sitemap.xml",
                                response(200, probe.EXPECTED_BODIES["v1"]["/sitemap.xml"]))[0]
    assert not probe.check_response("old_deploy", "exposed", "/sitemap.xml", response(200, probe.MARKER))[0]


def test_exposed_rejects_wrong_asset_fallback_with_marker():
    assert not probe.check_response(
        "old_deploy", "exposed", "/images/card.svg",
        response(200, probe.EXPECTED_BODIES["v1"]["/gallery/"]))[0]


def test_rejects_oversize_body():
    assert not probe.check_response("canonical", "safe", "/gallery/", response(200, b"x" * (1024*1024 + 1)))[0]


def test_explicit_windows_upload_bytes_are_compared_exactly_across_os(monkeypatch):
    """Ubuntu LF 체크아웃에서도 실제 Windows 배포 CRLF 본문만 정확히 허용."""
    path = "/gallery/"
    expected_lf = b"<main>safe</main>\n"
    monkeypatch.setitem(probe.EXPECTED_BODIES["v2"], path, expected_lf)
    expected_crlf = b"<main>safe</main>\r\n"
    assert probe.check_response("canonical", "safe", path,
                                response(200, expected_crlf), deployed_eol="crlf")[0]
    assert not probe.check_response("canonical", "safe", path,
                                    response(200, expected_lf), deployed_eol="crlf")[0]
    assert not probe.check_response("canonical", "safe", path,
                                    response(200, expected_crlf + b"x"), deployed_eol="crlf")[0]
    assert not probe.check_response("canonical", "safe", path,
                                    response(200, probe.MARKER + expected_crlf),
                                    deployed_eol="crlf")[0]


def test_invalid_newline_mode_cannot_bypass_exact_verification():
    with pytest.raises(ValueError, match="unsupported_deployed_eol"):
        probe._expected_deployed_body("v2", "/gallery/", "auto")
