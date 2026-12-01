"""일회용 SQLite·Django Client를 통한 실제 미들웨어 세션/쿠키·CSRF 검증.

pytest와 기존 origin_probe의 Django 설정 오염을 피하기 위해 격리 subprocess에서
인증 흐름을 구동한다. 외부 Discord 호출과 제품 DB 쓰기는 전혀 없다.
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile


def test_django_client_real_session_cookie_and_callback():
    result = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--isolated-django"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout) == {
        "csrf_cookie": True,
        "browser_session": True,
        "oauth_callback": True,
        "member_rechecked": True,
        "nonmember_denied": True,
        "logout_revoked": True,
        "fresh_browser_denied": True,
        "no_outbound_discord": True,
    }


def _isolated_django_client():
    from urllib.parse import parse_qs, urlsplit

    import django
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connections
    from django.http import HttpResponse
    from django.test import Client
    from django.urls import path

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from discord_provider import DiscordConfig, HttpResponse as ProviderResponse
    from django_oauth import DiscordDjangoOAuth

    def provider_json(payload, status=200):
        return ProviderResponse(status, "application/json",
                                json.dumps(payload).encode("utf-8"))

    class Transport:
        def __init__(self):
            self.calls = []
            self.responses = [
                provider_json({
                    "access_token": "synthetic-access",
                    "refresh_token": "synthetic-refresh",
                    "expires_in": 3600,
                    "scope": "identify guilds.members.read",
                    "token_type": "Bearer",
                }),
                provider_json({"id": "111111111111111111", "username": "sample-user"}),
                provider_json({
                    "roles": [], "joined_at": "2026-11-30T00:00:00+00:00",
                    "user": {"id": "111111111111111111"}, "pending": False,
                }),
                provider_json({
                    "roles": [], "joined_at": "2026-11-30T00:00:00+00:00",
                    "user": {"id": "111111111111111111"}, "pending": False,
                }),
                ProviderResponse(404, "text/plain", b"gone"),
            ]

        def __call__(self, method, path, headers, body, timeout):
            self.calls.append((method, path))
            assert self.responses, "Unexpected external provider call"
            return self.responses.pop(0)

    with tempfile.TemporaryDirectory(prefix="sp05-sessions-only-") as directory:
        settings.configure(
            SECRET_KEY="isolated-test-only-secret-key-keep-out-of-production",
            DEBUG=False,
            ALLOWED_HOSTS=["api.example.invalid"],
            ROOT_URLCONF=__name__,
            INSTALLED_APPS=["django.contrib.sessions"],
            DATABASES={
                "default": {
                    "ENGINE": "django.db.backends.sqlite3",
                    "NAME": str(Path(directory) / "sp05_sessions.sqlite3"),
                }
            },
            MIDDLEWARE=[
                "django.contrib.sessions.middleware.SessionMiddleware",
                "django.middleware.csrf.CsrfViewMiddleware",
            ],
            SESSION_ENGINE="django.contrib.sessions.backends.db",
            SESSION_COOKIE_SECURE=True,
            SESSION_COOKIE_HTTPONLY=True,
            SESSION_COOKIE_SAMESITE="Lax",
            SESSION_EXPIRE_AT_BROWSER_CLOSE=True,
            SESSION_COOKIE_AGE=1800,
            SESSION_SAVE_EVERY_REQUEST=False,
            CSRF_COOKIE_SECURE=True,
            CSRF_COOKIE_HTTPONLY=True,
            CSRF_COOKIE_SAMESITE="Lax",
            CSRF_TRUSTED_ORIGINS=[],
            USE_TZ=True,
        )
        django.setup()
        call_command("migrate", verbosity=0, interactive=False)

        claimed = set()

        def nonce_claim(value, _expires_at):
            if value in claimed:
                return False
            claimed.add(value)
            return True

        transport = Transport()
        oauth = DiscordDjangoOAuth(
            DiscordConfig(
                "123456789012345678", "synthetic-secret",
                "https://api.example.invalid/auth/callback/", "987654321098765432",
            ),
            transport=transport, nonce_claim=nonce_claim,
            registration_allowed=lambda user_id: user_id == "111111111111111111",
        )
        writes = []

        def write_work(request, *, verified_member):
            writes.append(verified_member.discord_id)
            return HttpResponse("saved")

        global urlpatterns
        urlpatterns = oauth.urls() + [
            path("works/register/", oauth.protect_registration(write_work)),
        ]
        host = "api.example.invalid"
        origin = f"https://{host}"
        client = Client(enforce_csrf_checks=True, HTTP_HOST=host)

        csrf = client.get("/auth/csrf/", secure=True)
        csrf_token = csrf.content.decode("ascii")
        csrf_cookie = client.cookies["csrftoken"]
        cookie_ok = (csrf.status_code == 200 and csrf_cookie["secure"]
                     and csrf_cookie["httponly"] and csrf_cookie["samesite"] == "Lax")
        start = client.post(
            "/auth/start/", {"return_to": "/manage/"},
            secure=True, HTTP_ORIGIN=origin, HTTP_X_CSRFTOKEN=csrf_token,
        )
        state = parse_qs(urlsplit(start["Location"]).query)["state"][0]
        session_cookie = client.cookies["sessionid"]
        browser_session = (
            start.status_code == 302 and session_cookie["secure"]
            and session_cookie["httponly"] and session_cookie["samesite"] == "Lax"
            and not session_cookie["expires"] and not session_cookie["max-age"]
        )
        callback = client.get(
            "/auth/callback/",
            {"code": "synthetic-code", "state": state, "iss": "https://discord.com"},
            secure=True,
        )
        callback_ok = (
            callback.status_code == 302 and callback["Location"] == "/manage/"
            and len(transport.calls) == 3 and len(claimed) == 1
            and "synthetic-access" not in str(callback.items())
        )
        write = client.post(
            "/works/register/", secure=True, HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        member_rechecked = (
            write.status_code == 200 and writes == ["111111111111111111"]
            and len(transport.calls) == 4
        )
        revoked = client.post(
            "/works/register/", secure=True, HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        no_membership = revoked.status_code == 403 and len(writes) == 1

        fresh = Client(enforce_csrf_checks=True, HTTP_HOST=host)
        fresh_csrf = fresh.get("/auth/csrf/", secure=True).content.decode("ascii")
        fresh_response = fresh.post(
            "/works/register/", secure=True, HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=fresh_csrf,
        )
        fresh_denied = fresh_response.status_code == 401
        logout = client.post(
            "/auth/logout/", secure=True, HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        after_logout = client.post(
            "/works/register/", secure=True, HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        logout_revoked = logout.status_code == 204 and after_logout.status_code in (401, 403)
        print(json.dumps({
            "csrf_cookie": bool(cookie_ok),
            "browser_session": bool(browser_session),
            "oauth_callback": bool(callback_ok),
            "member_rechecked": bool(member_rechecked),
            "nonmember_denied": bool(no_membership),
            "logout_revoked": bool(logout_revoked),
            "fresh_browser_denied": bool(fresh_denied),
            "no_outbound_discord": len(transport.calls) == 5,
        }))
        # Windows에서는 열린 SQLite 연결이 임시 DB 삭제를 막으므로 명시적으로 닫는다.
        connections.close_all()


if __name__ == "__main__" and sys.argv[1:] == ["--isolated-django"]:
    _isolated_django_client()
