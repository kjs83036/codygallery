"""SP-05 테스트 전용 Django OAuth/Origin 모형. 실제 Discord 요청을 하지 않는다."""

import secrets
import time
from urllib.parse import urlencode

from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.urls import path
from django.views.decorators.http import require_GET, require_POST


# 이 설정은 합성 테스트 환경 전용이며 운영 서비스에 배포하지 않는다.
SECRET_KEY = "synthetic-sp05-origin-fixture-do-not-deploy"
DEBUG = False
ALLOWED_HOSTS = ["api.gallery-test.ts.net"]
ROOT_URLCONF = "origin_probe"
INSTALLED_APPS = []
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]
SESSION_ENGINE = "django.contrib.sessions.backends.cache"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
SESSION_COOKIE_NAME = "sp05_session"
SESSION_COOKIE_AGE = 1800
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_SAVE_EVERY_REQUEST = False
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = []
USE_TZ = True

API_ORIGIN = "https://api.gallery-test.ts.net"
CALLBACK_URL = f"{API_ORIGIN}/auth/callback/"
MOCK_PROVIDER = "https://idp.invalid/authorize"
ALLOWED_RETURN_PATHS = {"/manage/"}
IDLE_SECONDS = 1800
STATE_SECONDS = 300


def now_seconds() -> int:
    return int(time.time())


def require_https(request) -> None:
    # Django는 Host를 읽는 시점에 ALLOWED_HOSTS를 검사한다.
    request.get_host()
    if not request.is_secure():
        raise PermissionDenied("HTTPS required")


def require_active_session(request) -> bool:
    last = request.session.get("last_interaction")
    if not request.session.get("synthetic_login") or last is None:
        return False
    elapsed = now_seconds() - last
    if elapsed < 0 or elapsed >= IDLE_SECONDS:
        request.session.flush()
        return False
    return True


@require_GET
def csrf_token(request):
    require_https(request)
    return HttpResponse(get_token(request), content_type="text/plain")


@require_GET
def auth_start(request):
    require_https(request)
    return_to = request.GET.get("return_to", "/manage/")
    if return_to not in ALLOWED_RETURN_PATHS:
        return HttpResponseBadRequest("invalid return path")
    state = secrets.token_urlsafe(32)
    request.session["oauth_state"] = state
    request.session["oauth_started"] = now_seconds()
    request.session["oauth_return"] = return_to
    query = urlencode({
        "response_type": "code", "client_id": "synthetic-only",
        "redirect_uri": CALLBACK_URL, "scope": "identify", "state": state,
    })
    response = HttpResponseRedirect(f"{MOCK_PROVIDER}?{query}")
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def auth_callback(request):
    require_https(request)
    expected = request.session.get("oauth_state")
    started = request.session.get("oauth_started")
    if (not expected or not request.GET.get("state")
            or not secrets.compare_digest(request.GET["state"], expected)
            or started is None or not 0 <= now_seconds() - started < STATE_SECONDS):
        return HttpResponseBadRequest("invalid OAuth state")
    if request.GET.get("code") != "synthetic-code-only":
        return HttpResponseBadRequest("mock code invalid")
    return_to = request.session.get("oauth_return", "/manage/")
    if return_to not in ALLOWED_RETURN_PATHS:
        return HttpResponseBadRequest("invalid return path")
    request.session.cycle_key()
    for key in ("oauth_state", "oauth_started", "oauth_return"):
        request.session.pop(key, None)
    request.session["synthetic_login"] = True
    request.session["last_interaction"] = now_seconds()
    return HttpResponseRedirect(return_to)


@require_GET
def manage(request):
    require_https(request)
    if not require_active_session(request):
        return HttpResponse(status=401)
    request.session["last_interaction"] = now_seconds()
    return HttpResponse("synthetic management only")


@require_POST
def save(request):
    require_https(request)
    if not require_active_session(request):
        return HttpResponse(status=401)
    request.session["last_interaction"] = now_seconds()
    return HttpResponse("synthetic write accepted")


@require_GET
def heartbeat(request):
    require_https(request)
    if not require_active_session(request):
        return HttpResponse(status=401)
    return HttpResponse("synthetic heartbeat")


@require_POST
def logout(request):
    require_https(request)
    request.session.flush()
    return HttpResponse(status=204)


urlpatterns = [
    path("csrf/", csrf_token),
    path("auth/start/", auth_start),
    path("auth/callback/", auth_callback),
    path("manage/", manage),
    path("manage/save/", save),
    path("heartbeat/", heartbeat),
    path("logout/", logout),
]
