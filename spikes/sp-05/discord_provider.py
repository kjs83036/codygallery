"""Discord OAuth2 공급자 어댑터. Django 앱과 독립적인 미통합 구현이다.

공식 문서(2026-12-01 확인):
https://docs.discord.com/developers/topics/oauth2
https://docs.discord.com/developers/resources/user

호출 전 Django 등 상위 계층에서 인증 시작 시 state를 세션에 결속하고,
콜백의 state·iss를 검증·일회용 소진해야 한다. PKCE S256 verifier 역시
해당 세션의 challenge와 결속해야 한다. 이 파일은 그 상태 관리나 콜백,
토큰 영속 저장, 사용자 권한 판정, 제품 등록 흐름을 구현하지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import base64
import http.client
import json
import re
import ssl
from typing import Callable, Mapping
from urllib.parse import quote, urlencode, urlsplit


AUTHORIZE_URL = "https://discord.com/oauth2/authorize"
TOKEN_PATH = "/api/oauth2/token"
USER_PATH = "/api/v10/users/@me"
MEMBER_PATH_PREFIX = "/api/v10/users/@me/guilds/"
SCOPES = frozenset({"identify", "guilds.members.read"})
MAX_RESPONSE_BYTES = 64 * 1024
_HOST = "discord.com"
_SNOWFLAKE = re.compile(r"[1-9][0-9]{0,19}\Z", re.ASCII)
_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}\Z", re.ASCII)
_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}\Z", re.ASCII)
_STATE = re.compile(r"[A-Za-z0-9_-]{32,256}\Z", re.ASCII)
_DNS_HOST = re.compile(r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z", re.ASCII)


class DiscordProviderError(Exception):
    """비밀값·응답 본문·예외 원문이 포함되지 않는 안정적인 오류 코드."""


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise DiscordProviderError(code)


def _snowflake(value: object) -> bool:
    return isinstance(value, str) and _SNOWFLAKE.fullmatch(value) is not None


def _secret(value: object, limit: int = 2048) -> bool:
    return (
        isinstance(value, str)
        and 1 <= len(value) <= limit
        and value.isascii()
        and all(33 <= ord(char) <= 126 for char in value)
    )


def _redirect_url(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "https"
            and not parsed.username
            and not parsed.password
            and parsed.port in (None, 443)
            and bool(parsed.hostname)
            and _DNS_HOST.fullmatch(parsed.hostname) is not None
            and not parsed.fragment
            and not parsed.query
            and parsed.path.startswith("/")
            and "\\" not in value
            and not any(ord(char) < 33 or ord(char) > 126 for char in value)
        )
    except ValueError:
        return False


@dataclass(frozen=True)
class DiscordConfig:
    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str = ""
    guild_id: str = ""

    def __post_init__(self) -> None:
        _require(_snowflake(self.client_id), "discord_config_invalid")
        _require(_secret(self.client_secret), "discord_config_invalid")
        _require(_redirect_url(self.redirect_uri), "discord_config_invalid")
        _require(_snowflake(self.guild_id), "discord_config_invalid")


@dataclass(frozen=True)
class OAuthTokens:
    access_token: str = field(repr=False)
    refresh_token: str | None = field(repr=False)
    expires_in: int


@dataclass(frozen=True)
class DiscordIdentity:
    user_id: str
    username: str


@dataclass(frozen=True)
class GuildMembership:
    user_id: str
    guild_id: str
    nickname: str | None


@dataclass(frozen=True)
class OAuthCheck:
    identity: DiscordIdentity
    membership: GuildMembership | None
    tokens: OAuthTokens = field(repr=False)


@dataclass(frozen=True)
class HttpResponse:
    status: int
    content_type: str
    body: bytes = field(repr=False)


Transport = Callable[[str, str, Mapping[str, str], bytes | None, float], HttpResponse]


def authorization_url(config: DiscordConfig, *, state: str, code_challenge: str) -> str:
    """상위 계층에서 생성·보관한 state 및 S256 challenge만 URL에 넣는다."""
    _require(isinstance(state, str) and _STATE.fullmatch(state) is not None,
             "discord_state_invalid")
    _require(isinstance(code_challenge, str) and _CHALLENGE.fullmatch(code_challenge) is not None,
             "discord_pkce_invalid")
    query = urlencode({
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "scope": " ".join(sorted(SCOPES)),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }, quote_via=quote)
    return f"{AUTHORIZE_URL}?{query}"


def _allowed(method: str, path: str) -> bool:
    if method == "POST":
        return path == TOKEN_PATH
    if method == "GET":
        return path == USER_PATH or (
            path.startswith(MEMBER_PATH_PREFIX)
            and path.endswith("/member")
            and _snowflake(path[len(MEMBER_PATH_PREFIX):-len("/member")])
        )
    return False


def _https_transport(
    method: str, path: str, headers: Mapping[str, str],
    body: bytes | None, timeout: float,
) -> HttpResponse:
    # 호스트·포트 고정, 표준 인증서/호스트명 검증. 리다이렉트 및 프록시를 따르지 않는다.
    _require(_allowed(method, path), "discord_endpoint_not_allowed")
    connection = None
    try:
        connection = http.client.HTTPSConnection(
            _HOST, 443, timeout=timeout, context=ssl.create_default_context()
        )
        connection.request(method, path, body=body, headers=dict(headers))
        response = connection.getresponse()
        declared = response.getheader("Content-Length")
        if declared is not None:
            try:
                length = int(declared)
            except (TypeError, ValueError):
                raise DiscordProviderError("discord_response_too_large") from None
            _require(0 <= length <= MAX_RESPONSE_BYTES, "discord_response_too_large")
        data = response.read(MAX_RESPONSE_BYTES + 1)
        _require(len(data) <= MAX_RESPONSE_BYTES, "discord_response_too_large")
        return HttpResponse(
            status=response.status,
            content_type=response.getheader("Content-Type", ""),
            body=data,
        )
    except DiscordProviderError:
        raise
    except Exception:
        raise DiscordProviderError("discord_transport_failed") from None
    finally:
        if connection is not None:
            connection.close()


def _send(
    method: str, path: str, headers: Mapping[str, str],
    body: bytes | None, timeout: float, transport: Transport | None,
) -> HttpResponse:
    _require(_allowed(method, path), "discord_endpoint_not_allowed")
    _require(type(timeout) in (int, float) and 0.1 <= timeout <= 10,
             "discord_timeout_invalid")
    _require(body is None or len(body) <= 8192, "discord_request_too_large")
    safe_headers = {"Accept": "application/json", "Accept-Encoding": "identity",
                    "Cache-Control": "no-store", **headers}
    try:
        response = (transport or _https_transport)(method, path, safe_headers, body, timeout)
        _require(isinstance(response, HttpResponse), "discord_invalid_response")
        _require(type(response.status) is int and 100 <= response.status <= 599,
                 "discord_invalid_response")
        _require(isinstance(response.body, bytes)
                 and len(response.body) <= MAX_RESPONSE_BYTES, "discord_response_too_large")
        _require(isinstance(response.content_type, str), "discord_invalid_response")
        return response
    except DiscordProviderError:
        raise
    except Exception:
        # 소켓·모의 전송 구현의 예외에 토큰·URL이 들어 있어도 호출자에게 전달하지 않는다.
        raise DiscordProviderError("discord_transport_failed") from None


def _json_response(response: HttpResponse) -> dict:
    _require(response.status == 200, "discord_remote_rejected")
    _require(response.content_type.split(";", 1)[0].strip().lower() == "application/json",
             "discord_invalid_response")

    def unique_pairs(pairs: list[tuple[str, object]]) -> dict:
        result: dict = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    try:
        payload = json.loads(response.body.decode("utf-8"), object_pairs_hook=unique_pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise DiscordProviderError("discord_invalid_response") from None
    _require(isinstance(payload, dict), "discord_invalid_response")
    return payload


def exchange_code(
    config: DiscordConfig, *, code: str, code_verifier: str,
    transport: Transport | None = None, timeout: float = 5.0,
) -> OAuthTokens:
    """상위 앱에서 state·iss·PKCE 세션 결속을 검증한 콜백만 전달해야 한다."""
    _require(_secret(code), "discord_code_invalid")
    _require(isinstance(code_verifier, str) and _VERIFIER.fullmatch(code_verifier) is not None,
             "discord_pkce_invalid")
    body = urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": config.redirect_uri,
        "code_verifier": code_verifier,
    }).encode("ascii")
    basic = base64.b64encode(
        f"{config.client_id}:{config.client_secret}".encode("ascii")
    ).decode("ascii")
    response = _send("POST", TOKEN_PATH, {
        "Authorization": f"Basic {basic}",
        "Content-Type": "application/x-www-form-urlencoded",
    }, body, timeout, transport)
    payload = _json_response(response)
    token_type = payload.get("token_type")
    _require(isinstance(token_type, str) and token_type.casefold() == "bearer",
             "discord_invalid_token")
    _require(_secret(payload.get("access_token")), "discord_invalid_token")
    refresh_token = payload.get("refresh_token")
    _require(refresh_token is None or _secret(refresh_token), "discord_invalid_token")
    expires_in = payload.get("expires_in")
    _require(type(expires_in) is int and 0 < expires_in <= 31_536_000,
             "discord_invalid_token")
    scope = payload.get("scope")
    _require(isinstance(scope, str) and set(scope.split()) == SCOPES
             and len(scope.split()) == len(SCOPES), "discord_scope_invalid")
    return OAuthTokens(
        access_token=payload["access_token"],
        refresh_token=refresh_token,
        expires_in=expires_in,
    )


def get_current_user(
    access_token: str, *, transport: Transport | None = None, timeout: float = 5.0,
) -> DiscordIdentity:
    _require(_secret(access_token), "discord_token_invalid")
    response = _send("GET", USER_PATH, {
        "Authorization": f"Bearer {access_token}",
    }, None, timeout, transport)
    payload = _json_response(response)
    _require(_snowflake(payload.get("id")), "discord_invalid_user")
    username = payload.get("username")
    _require(isinstance(username, str) and 1 <= len(username) <= 100
             and not any(ord(char) < 32 for char in username), "discord_invalid_user")
    _require("email" not in payload, "discord_unexpected_user_data")
    return DiscordIdentity(user_id=payload["id"], username=username)


def get_guild_membership(
    access_token: str, guild_id: str, *, user_id: str,
    transport: Transport | None = None, timeout: float = 5.0,
) -> GuildMembership | None:
    _require(_secret(access_token), "discord_token_invalid")
    _require(_snowflake(guild_id) and _snowflake(user_id), "discord_id_invalid")
    response = _send(
        "GET", f"{MEMBER_PATH_PREFIX}{guild_id}/member",
        {"Authorization": f"Bearer {access_token}"}, None, timeout, transport,
    )
    if response.status == 404:
        return None
    payload = _json_response(response)
    roles = payload.get("roles")
    _require(isinstance(roles, list) and all(_snowflake(role) for role in roles),
             "discord_invalid_member")
    joined_at = payload.get("joined_at")
    _require(isinstance(joined_at, str) and bool(joined_at),
             "discord_invalid_member")
    pending = payload.get("pending")
    _require(pending is not True, "discord_member_pending")
    _require(pending is None or pending is False, "discord_invalid_member")
    embedded_user = payload.get("user")
    if embedded_user is not None:
        _require(isinstance(embedded_user, dict)
                 and embedded_user.get("id") == user_id, "discord_member_mismatch")
    nickname = payload.get("nick")
    _require(nickname is None or (
        isinstance(nickname, str) and len(nickname) <= 100
        and not any(ord(char) < 32 for char in nickname)
    ), "discord_invalid_member")
    return GuildMembership(user_id=user_id, guild_id=guild_id, nickname=nickname)


def authenticate_callback_code(
    config: DiscordConfig, *, code: str, code_verifier: str,
    transport: Transport | None = None, timeout: float = 5.0,
) -> OAuthCheck:
    """외부 앱의 state/iss 검증 후 호출하는 code→token→user→guild 조회 묶음."""
    tokens = exchange_code(
        config, code=code, code_verifier=code_verifier,
        transport=transport, timeout=timeout,
    )
    identity = get_current_user(
        tokens.access_token, transport=transport, timeout=timeout,
    )
    membership = get_guild_membership(
        tokens.access_token, config.guild_id, user_id=identity.user_id,
        transport=transport, timeout=timeout,
    )
    return OAuthCheck(identity=identity, membership=membership, tokens=tokens)
