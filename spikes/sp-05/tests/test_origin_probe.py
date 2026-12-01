"""SP-05 합성 origin/CSRF/OAuth state/유휴 세션 경계 검증."""

import os
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import django
import pytest
from django.test import Client


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_previous_settings_module = os.environ.get("DJANGO_SETTINGS_MODULE")
os.environ["DJANGO_SETTINGS_MODULE"] = "origin_probe"
try:
    django.setup()
finally:
    if _previous_settings_module is None:
        os.environ.pop("DJANGO_SETTINGS_MODULE", None)
    else:
        os.environ["DJANGO_SETTINGS_MODULE"] = _previous_settings_module

from origin_probe import API_ORIGIN, CALLBACK_URL


@pytest.fixture
def client():
    return Client(enforce_csrf_checks=True, HTTP_HOST="api.gallery-test.ts.net")


def oauth_state(client, now=1000):
    with patch("origin_probe.now_seconds", return_value=now):
        response = client.get("/auth/start/", secure=True)
    assert response.status_code == 302
    url = urlsplit(response["Location"])
    query = parse_qs(url.query)
    assert (url.scheme, url.hostname, url.path) == ("https", "idp.invalid", "/authorize")
    assert query["redirect_uri"] == [CALLBACK_URL]
    assert query["scope"] == ["identify"]
    return query["state"][0]


def login(client, now=1000):
    state = oauth_state(client, now)
    with patch("origin_probe.now_seconds", return_value=now):
        response = client.get("/auth/callback/", {
            "state": state, "code": "synthetic-code-only"}, secure=True)
    assert response.status_code == 302 and response["Location"] == "/manage/"


def csrf(client):
    response = client.get("/csrf/", secure=True)
    assert response.status_code == 200
    return response.content.decode("ascii")


def test_secure_cookie_scope_and_browser_close(client):
    login(client)
    cookie = client.cookies["sp05_session"]
    assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "Lax"
    assert not cookie["domain"] and not cookie["max-age"] and not cookie["expires"]
    token = csrf(client)
    assert token
    csrf_cookie = client.cookies["csrftoken"]
    assert csrf_cookie["secure"] and csrf_cookie["httponly"]
    assert csrf_cookie["samesite"] == "Lax" and not csrf_cookie["domain"]


@pytest.mark.parametrize("return_to", ["https://evil.invalid/", "//evil.invalid/", "/admin/", "/manage/?next=//evil.invalid"])
def test_untrusted_return_path_rejected(client, return_to):
    assert client.get("/auth/start/", {"return_to": return_to}, secure=True).status_code == 400


def test_invalid_missing_and_reused_oauth_state(client):
    state = oauth_state(client)
    callback = "/auth/callback/"
    assert client.get(callback, {"code": "synthetic-code-only"}, secure=True).status_code == 400
    assert client.get(callback, {"state": "wrong", "code": "synthetic-code-only"}, secure=True).status_code == 400
    assert client.get(callback, {"state": state, "code": "bad"}, secure=True).status_code == 400
    with patch("origin_probe.now_seconds", return_value=1000):
        assert client.get(callback, {"state": state, "code": "synthetic-code-only"}, secure=True).status_code == 302
        assert client.get(callback, {"state": state, "code": "synthetic-code-only"}, secure=True).status_code == 400


@pytest.mark.parametrize("elapsed", [-1, 300, 301])
def test_state_outside_five_minute_window_rejected(client, elapsed):
    state = oauth_state(client)
    with patch("origin_probe.now_seconds", return_value=1000 + elapsed):
        assert client.get("/auth/callback/", {
            "state": state, "code": "synthetic-code-only"}, secure=True).status_code == 400


def test_separate_static_origin_does_not_get_csrf_or_cors_access(client):
    login(client)
    token = csrf(client)
    with patch("origin_probe.now_seconds", return_value=1001):
        response = client.post("/manage/save/", secure=True, HTTP_ORIGIN="https://gallery.pages.dev",
                               HTTP_X_CSRFTOKEN=token)
        assert response.status_code == 403
        assert "Access-Control-Allow-Origin" not in response
        response = client.post("/manage/save/", secure=True,
                               HTTP_ORIGIN=API_ORIGIN, HTTP_X_CSRFTOKEN=token)
        assert response.status_code == 200


def test_csrf_missing_and_http_disallowed_with_spoofed_proxy_header(client):
    login(client)
    with patch("origin_probe.now_seconds", return_value=1001):
        assert client.post("/manage/save/", secure=True, HTTP_ORIGIN=API_ORIGIN).status_code == 403
        assert client.post("/manage/save/", HTTP_X_FORWARDED_PROTO="https").status_code == 403


def test_heartbeat_does_not_refresh_session_but_interactive_post_does(client):
    login(client)
    token = csrf(client)
    with patch("origin_probe.now_seconds", return_value=2799):
        assert client.get("/heartbeat/", secure=True).status_code == 200
    with patch("origin_probe.now_seconds", return_value=2800):
        assert client.get("/manage/", secure=True).status_code == 401

    login(client, now=3000)
    token = csrf(client)
    with patch("origin_probe.now_seconds", return_value=3999):
        assert client.post("/manage/save/", secure=True, HTTP_ORIGIN=API_ORIGIN,
                           HTTP_X_CSRFTOKEN=token).status_code == 200
    with patch("origin_probe.now_seconds", return_value=5798):
        assert client.get("/manage/", secure=True).status_code == 200
    with patch("origin_probe.now_seconds", return_value=5799):
        assert client.get("/manage/", secure=True).status_code == 200
    with patch("origin_probe.now_seconds", return_value=7599):
        assert client.get("/manage/", secure=True).status_code == 401


def test_logout_invalidates_session(client):
    login(client)
    token = csrf(client)
    with patch("origin_probe.now_seconds", return_value=1001):
        assert client.post("/logout/", secure=True, HTTP_ORIGIN=API_ORIGIN,
                           HTTP_X_CSRFTOKEN=token).status_code == 204
        assert client.get("/manage/", secure=True).status_code == 401


def test_backward_clock_change_fails_closed(client):
    login(client, now=1000)
    with patch("origin_probe.now_seconds", return_value=999):
        assert client.get("/manage/", secure=True).status_code == 401


def test_different_tailscale_hostname_is_rejected(client):
    assert client.get("/auth/start/", secure=True,
                      HTTP_HOST="old-other-node.ts.net").status_code == 400
    assert client.get("/auth/start/", secure=True,
                      HTTP_HOST="api.gallery-test.ts.net.evil.invalid").status_code == 400
