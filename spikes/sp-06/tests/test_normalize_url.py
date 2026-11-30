"""실제 DNS/HTTP 호출 없이 URL 구문 정규화와 보존 정책의 경계를 검증한다."""

import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from normalize_url import normalize_url


@pytest.mark.parametrize(("raw", "key"), [
    ("https://Example.COM", "https://example.com/"),
    ("https://example.com:443/", "https://example.com/"),
    ("http://Example.COM:80/", "http://example.com/"),
    ("https://example.com/Path", "https://example.com/Path"),
    ("https://example.com/path?item=1&sort=desc", "https://example.com/path?item=1&sort=desc"),
    ("https://example.com/app/#/product/1", "https://example.com/app/#/product/1"),
    ("https://example.com/?utm_source=course", "https://example.com/?utm_source=course"),
    ("https://xn--3e0b707e.example/", "https://xn--3e0b707e.example/"),
])
def test_supported_url_keeps_navigation_and_generates_independent_key(raw, key):
    candidate = normalize_url(raw)
    assert candidate.navigation_url == raw
    assert candidate.identity_key == key


@pytest.mark.parametrize("raw", [
    "", " example.com", "https://example.com/ a", "https://example.com\t.evil.invalid",
    "https://example.com\\@evil.invalid/", "https://example.com/%XX",
    "ftp://example.com", "javascript:alert(1)", "//example.com/path", "https:example.com",
    "https://user:pass@example.com/", "https://example.com:8443/", "http://example.com:443/",
    "https://example.com:", "https://example.com:abc/", "https://example.com:65536/",
    "https://localhost/", "https://test.local/", "https://127.0.0.1/",
    "https://10.0.0.2/", "http://169.254.169.254/", "https://[::1]/",
    "https://127.1/", "https://2130706433/", "https://example.com./",
    "https://-invalid.example/", "https://example.invalid./", "https://우리말.example/",
    "https://xn--a.example.com/", "https://example.com/\u202eadmin",
    "https://example.com/\u200bdestination",
    "https://a.example/" + "q" * 2048,
])
def test_unsafe_unsupported_or_ambiguous_forms_rejected(raw):
    with pytest.raises(ValueError):
        normalize_url(raw)


@pytest.mark.parametrize(("a", "b"), [
    ("http://example.com/", "https://example.com/"),
    ("https://example.com/App", "https://example.com/app"),
    ("https://example.com/p?x=1&y=2", "https://example.com/p?y=2&x=1"),
    ("https://example.com/app/#/a", "https://example.com/app/#/b"),
    ("https://example.com/p?item=1", "https://example.com/p?item=2"),
])
def test_different_meaning_kept_distinct_until_policy_decision(a, b):
    assert normalize_url(a).identity_key != normalize_url(b).identity_key


def test_host_case_and_default_port_have_equal_key_only():
    a = normalize_url("https://Example.com")
    b = normalize_url("https://example.com:443/")
    assert a.identity_key == b.identity_key
    assert a.navigation_url != b.navigation_url
