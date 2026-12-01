"""SP-05 실서비스 Django 콜백에 결합할 수 있는 최소 인증 경계.

기존 origin_probe는 합성 모형이므로 이 모듈에서 사용하지 않는다.
구성·URL 연결·공유 원자 nonce 저장소·등록 제한 정책·세션 DB는 제품 앱이
제공해야 한다. nonce_claim(해시, 만료초)은 전체 프로세스/노드에서 한 번만
True를 돌려주는 원자 연산이어야 한다. 미제공 시 콜백은 실패한다.
실제 Discord 인증이나 제품 CRUD/브라우저 검증을 완료한 구현은 아니다.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import math
import secrets
import time
from functools import wraps
from typing import Callable
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.http import HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.urls import path
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie

from discord_provider import (
    DiscordConfig, DiscordProviderError, DiscordIdentity, GuildMembership,
    Transport, authenticate_callback_code, authorization_url, get_guild_membership,
)


ISSUER = "https://discord.com"
STATE_LIFETIME_SECONDS = 300
IDLE_SECONDS = 1800
_PENDING = "sp05_oauth_pending"
_AUTH = "sp05_authenticated"
_RETURN_PATHS = frozenset({"/manage/"})
_SERVER_SESSION_ENGINES = frozenset({
    "django.contrib.sessions.backends.db",
    "django.contrib.sessions.backends.cached_db",
})

# 반환 코드는 고정이며 사용자 입력·Discord 응답/토큰을 본문에 포함하지 않는다.
_ERROR_TEXT = {
    400: "OAuth callback rejected",
    401: "Authentication required",
    403: "Permission denied",
    405: "Method not allowed",
    503: "Authentication temporarily unavailable",
}


@dataclass(frozen=True)
class VerifiedMember:
    discord_id: str
    nickname: str | None


class _Denied(Exception):
    def __init__(self, status: int):
        self.status = status
        super().__init__("authentication_boundary_rejected")


def _response(response: HttpResponse) -> HttpResponse:
    response["Cache-Control"] = "no-store, private"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _failure(status: int) -> HttpResponse:
    return _response(HttpResponse(_ERROR_TEXT[status], status=status, content_type="text/plain"))


def _single_param(request, name: str) -> str | None:
    if name not in request.GET:
        return None
    values = request.GET.getlist(name)
    if len(values) != 1 or not isinstance(values[0], str):
        raise _Denied(400)
    return values[0]


class DiscordDjangoOAuth:
    """외부 제품이 URLConf에 연결하고 의존성을 제공하는 인증/가입 권한 게이트."""

    def __init__(
        self,
        config: DiscordConfig,
        *,
        nonce_claim: Callable[[str, int], bool] | None = None,
        registration_allowed: Callable[[str], bool] | None = None,
        transport: Transport | None = None,
        clock: Callable[[], int | float] = time.time,
    ):
        self.config = config
        self.nonce_claim = nonce_claim
        self.registration_allowed = registration_allowed
        self.transport = transport
        self.clock = clock
        redirect = urlsplit(config.redirect_uri)
        if redirect.path != "/auth/callback/" or redirect.query or redirect.fragment:
            raise ValueError("discord_callback_path_invalid")
        self.origin = f"{redirect.scheme}://{redirect.netloc}"

    def urls(self):
        """제품 URLConf의 최상위 경로에 연결해야 한다."""
        return [
            path("auth/csrf/", ensure_csrf_cookie(self.csrf), name="sp05-csrf"),
            path("auth/start/", csrf_protect(self.start), name="sp05-start"),
            path("auth/callback/", self.callback, name="sp05-callback"),
            path("auth/logout/", csrf_protect(self.logout), name="sp05-logout"),
        ]

    def _now(self) -> int:
        try:
            value = self.clock()
            if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
                raise ValueError
            return int(value)
        except Exception:
            raise _Denied(503) from None

    def _boundary(self, request, *, unsafe: bool = False, callback: bool = False) -> None:
        # Cookie·CSRF의 핵심 요구를 장래 제품 배포 설정에서 누락하면 공개 거부.
        required = (
            settings.SESSION_ENGINE in _SERVER_SESSION_ENGINES
            and settings.SESSION_EXPIRE_AT_BROWSER_CLOSE
            and settings.SESSION_COOKIE_SECURE
            and settings.SESSION_COOKIE_HTTPONLY
            and settings.SESSION_COOKIE_SAMESITE == "Lax"
            and type(settings.SESSION_COOKIE_AGE) is int
            and 0 < settings.SESSION_COOKIE_AGE <= IDLE_SECONDS
            and not settings.SESSION_SAVE_EVERY_REQUEST
            and settings.CSRF_COOKIE_SECURE
            and settings.CSRF_COOKIE_HTTPONLY
            and settings.CSRF_COOKIE_SAMESITE == "Lax"
        )
        if not required:
            raise _Denied(503)
        try:
            origin = f"{request.scheme}://{request.get_host()}"
        except (ValueError, DisallowedHost):
            raise _Denied(403) from None
        if not request.is_secure() or origin != self.origin:
            raise _Denied(403)
        if callback and request.build_absolute_uri(request.path) != self.config.redirect_uri:
            raise _Denied(403)
        if unsafe and request.META.get("HTTP_ORIGIN") != self.origin:
            raise _Denied(403)

    def _run(self, operation) -> HttpResponse:
        try:
            return _response(operation())
        except _Denied as error:
            return _failure(error.status)
        except DiscordProviderError:
            return _failure(503)

    def csrf(self, request) -> HttpResponse:
        def process():
            if request.method != "GET":
                return HttpResponseNotAllowed(["GET"])
            self._boundary(request)
            token = get_token(request)
            return HttpResponse(token, content_type="text/plain")
        return self._run(process)

    def start(self, request) -> HttpResponse:
        def process():
            if request.method != "POST":
                return HttpResponseNotAllowed(["POST"])
            self._boundary(request, unsafe=True)
            return_to = request.POST.get("return_to", "/manage/")
            if return_to not in _RETURN_PATHS or len(request.POST.getlist("return_to")) > 1:
                raise _Denied(400)

            now = self._now()
            state = secrets.token_urlsafe(32)
            verifier = secrets.token_urlsafe(64)
            challenge = base64.urlsafe_b64encode(
                hashlib.sha256(verifier.encode("ascii")).digest()
            ).rstrip(b"=").decode("ascii")
            # 시작한 세션에만 state/PKCE를 결속한다. 이전 인증/대기값은 폐기한다.
            request.session.pop(_AUTH, None)
            request.session.pop(_PENDING, None)
            request.session.cycle_key()
            request.session[_PENDING] = {
                "state": state,
                "verifier": verifier,
                "started": now,
                "return_to": return_to,
                "redirect_uri": self.config.redirect_uri,
            }
            request.session.set_expiry(0)
            return HttpResponseRedirect(
                authorization_url(self.config, state=state, code_challenge=challenge)
            )
        return self._run(process)

    def callback(self, request) -> HttpResponse:
        def process():
            if request.method != "GET":
                return HttpResponseNotAllowed(["GET"])
            self._boundary(request, callback=True)
            # 외부의 임의 GET 콜백으로 기존 로그인·정상 대기값을 파기할 수 없다.
            # 올바른 state일 때만 대기 상태를 외부 코드 교환 전에 소진한다.
            pending = request.session.get(_PENDING)
            if not isinstance(pending, dict):
                raise _Denied(400)
            now = self._now()
            state = _single_param(request, "state")
            expected = pending.get("state")
            started = pending.get("started")
            verifier = pending.get("verifier")
            if (type(state) is not str or not state.isascii() or not 32 <= len(state) <= 256
                    or type(expected) is not str or not expected.isascii()
                    or len(expected) < 32 or len(expected) > 256
                    or not secrets.compare_digest(state, expected)):
                raise _Denied(400)
            request.session.pop(_PENDING, None)
            request.session.modified = True
            if (type(started) is not int or not 0 <= now - started < STATE_LIFETIME_SECONDS
                    or type(verifier) is not str or not 43 <= len(verifier) <= 128
                    or not verifier.isascii()
                    or type(pending.get("return_to")) is not str
                    or pending["return_to"] not in _RETURN_PATHS
                    or pending.get("redirect_uri") != self.config.redirect_uri):
                raise _Denied(400)
            # Discord 문서의 RFC 9207 iss를 필수로 검증한다.
            if _single_param(request, "iss") != ISSUER:
                raise _Denied(400)
            if _single_param(request, "error") is not None:
                raise _Denied(400)
            if set(request.GET) != {"code", "state", "iss"}:
                raise _Denied(400)
            code = _single_param(request, "code")
            if (not isinstance(code, str) or not 1 <= len(code) <= 2048
                    or not code.isascii()
                    or any(ord(char) < 33 or ord(char) > 126 for char in code)):
                raise _Denied(400)
            # 세션 pop만으로는 병렬 콜백의 단 한 번 처리를 증명할 수 없다.
            # 제품에서 공유 영속 저장소의 atomic claim을 반드시 주입해야 한다.
            if self.nonce_claim is None:
                raise _Denied(503)
            state_digest = hashlib.sha256(state.encode("ascii")).hexdigest()
            try:
                claimed = self.nonce_claim(state_digest, started + STATE_LIFETIME_SECONDS)
            except Exception:
                raise _Denied(503) from None
            if claimed is not True:
                raise _Denied(400)
            request.session.pop(_AUTH, None)
            verified = authenticate_callback_code(
                self.config, code=code, code_verifier=verifier,
                transport=self.transport,
            )
            expires_at = now + verified.tokens.expires_in
            request.session.cycle_key()
            # 서버측 Django 세션에만 access token을 둔다. refresh token·이메일
            # 및 인증 응답 원문은 저장하지 않는다. 만료 시 재로그인이 필요하다.
            request.session[_AUTH] = {
                "discord_id": verified.identity.user_id,
                "access_token": verified.tokens.access_token,
                "token_expires_at": expires_at,
                "last_interaction": now,
            }
            request.session.set_expiry(0)
            return HttpResponseRedirect(pending["return_to"])
        return self._run(process)

    def _active(self, request) -> tuple[DiscordIdentity, str]:
        self._boundary(request)
        auth = request.session.get(_AUTH)
        if not isinstance(auth, dict):
            raise _Denied(401)
        now = self._now()
        user_id = auth.get("discord_id")
        access = auth.get("access_token")
        last = auth.get("last_interaction")
        expires_at = auth.get("token_expires_at")
        if (not isinstance(user_id, str) or not user_id.isascii() or not user_id.isdecimal()
                or not isinstance(access, str) or not access
                or type(last) is not int or type(expires_at) is not int
                or now < last or now - last >= IDLE_SECONDS or now >= expires_at):
            request.session.flush()
            raise _Denied(401)
        return DiscordIdentity(user_id=user_id, username=""), access

    def _member(self, request) -> VerifiedMember:
        identity, access = self._active(request)
        membership: GuildMembership | None = get_guild_membership(
            access, self.config.guild_id, user_id=identity.user_id,
            transport=self.transport,
        )
        if membership is None:
            raise _Denied(403)
        if self.registration_allowed is None:
            # 등록 제한·탈퇴·관리자 정책이 확정되지 않은 제품에서 우회 허용 금지.
            raise _Denied(503)
        try:
            allowed = self.registration_allowed(identity.user_id)
        except Exception:
            raise _Denied(503) from None
        if allowed is not True:
            raise _Denied(403)
        return VerifiedMember(discord_id=identity.user_id, nickname=membership.nickname)

    def protect_registration(self, view):
        """제품 등록/수정 POST를 감싸 매 요청 가입·등록 제한 검사를 실행한다."""
        @wraps(view)
        @csrf_protect
        def protected(request, *args, **kwargs):
            def process():
                if request.method != "POST":
                    return HttpResponseNotAllowed(["POST"])
                self._boundary(request, unsafe=True)
                actor = self._member(request)
                interaction_at = self._now()
                response = view(request, *args, verified_member=actor, **kwargs)
                if 200 <= response.status_code < 400:
                    request.session[_AUTH]["last_interaction"] = interaction_at
                    request.session.modified = True
                return response
            return self._run(process)
        return protected

    def protect_identity(self, view):
        """본인 삭제처럼 서버 탈퇴 후에도 필요한 작업의 인증·CSRF 경계.

        이 게이트는 현재 Discord 가입/등록 제한 권한을 부여하지 않는다.
        대상 작품 소유권과 실제 공개 제거 보장은 호출자가 별도 검사한다.
        """
        @wraps(view)
        @csrf_protect
        def protected(request, *args, **kwargs):
            def process():
                if request.method != "POST":
                    return HttpResponseNotAllowed(["POST"])
                self._boundary(request, unsafe=True)
                identity, _token = self._active(request)
                interaction_at = self._now()
                response = view(request, *args, discord_id=identity.user_id, **kwargs)
                if 200 <= response.status_code < 400:
                    request.session[_AUTH]["last_interaction"] = interaction_at
                    request.session.modified = True
                return response
            return self._run(process)
        return protected

    def logout(self, request) -> HttpResponse:
        def process():
            if request.method != "POST":
                return HttpResponseNotAllowed(["POST"])
            self._boundary(request, unsafe=True)
            request.session.flush()
            return HttpResponse(status=204)
        return self._run(process)
