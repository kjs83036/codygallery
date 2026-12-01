"""네트워크 호출 없이 Discord OAuth 공급자 어댑터의 실패 차단 계약 검증."""

import base64
import http.client
import json
import ssl
import sys
from pathlib import Path
from unittest import TestCase, mock
from urllib.parse import parse_qs, urlsplit


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from discord_provider import (
    AUTHORIZE_URL, MAX_RESPONSE_BYTES, MEMBER_PATH_PREFIX, SCOPES, TOKEN_PATH,
    USER_PATH, DiscordConfig, DiscordProviderError, HttpResponse,
    _allowed, _https_transport, authenticate_callback_code, authorization_url,
    exchange_code, get_current_user, get_guild_membership,
)


CLIENT = "123456789012345678"
GUILD = "987654321098765432"
USER = "111111111111111111"
ACCESS = "fake-access-token"
REFRESH = "fake-refresh-token"
SECRET = "fake-client-secret"
STATE = "S" * 48
VERIFIER = "V" * 64
CHALLENGE = "C" * 43


def json_response(payload, *, status=200, content_type="application/json"):
    return HttpResponse(status, content_type, json.dumps(payload).encode("utf-8"))


def good_token():
    return json_response({
        "access_token": ACCESS,
        "refresh_token": REFRESH,
        "token_type": "Bearer",
        "expires_in": 604800,
        "scope": "identify guilds.members.read",
    })


def good_user():
    return json_response({"id": USER, "username": "test-user"})


def good_member():
    return json_response({
        "user": {"id": USER},
        "roles": [],
        "joined_at": "2026-11-01T00:00:00+00:00",
        "nick": "학생",
        "pending": False,
    })


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, path, headers, body, timeout):
        self.calls.append((method, path, dict(headers), body, timeout))
        if not self.responses:
            raise AssertionError("unexpected transport request")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class DiscordProviderContractTests(TestCase):
    def setUp(self):
        self.config = DiscordConfig(CLIENT, SECRET, "https://api.example.invalid/auth/callback/", GUILD)

    def test_official_authorize_url_is_exact_and_pkce_s256(self):
        url = authorization_url(self.config, state=STATE, code_challenge=CHALLENGE)
        parsed = urlsplit(url)
        self.assertEqual((parsed.scheme, parsed.netloc, parsed.path),
                         ("https", "discord.com", "/oauth2/authorize"))
        self.assertEqual(url.split("?", 1)[0], AUTHORIZE_URL)
        query = parse_qs(parsed.query)
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["client_id"], [CLIENT])
        self.assertEqual(query["redirect_uri"], [self.config.redirect_uri])
        self.assertEqual(set(query["scope"][0].split()), SCOPES)
        self.assertEqual(query["state"], [STATE])
        self.assertEqual(query["code_challenge"], [CHALLENGE])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertNotIn("email", url)
        self.assertNotIn(SECRET, url)

    def test_reject_untrusted_config_and_unsupplied_pkce_inputs(self):
        bad_uris = (
            "http://api.example.invalid/callback/",
            "https://user@api.example.invalid/callback/",
            "https://api.example.invalid:444/callback/",
            "https://api.example.invalid/callback/?next=https://evil.invalid",
            "https://api.example.invalid/callback/#token",
            "https://api.example.invalid\\@evil.invalid/callback",
            "https://localhost/callback/",
        )
        for redirect in bad_uris:
            with self.subTest(redirect=redirect), self.assertRaises(DiscordProviderError):
                DiscordConfig(CLIENT, SECRET, redirect, GUILD)
        for guild in ("", "../../evil", "0", "２３"):
            with self.subTest(guild=guild), self.assertRaises(DiscordProviderError):
                DiscordConfig(CLIENT, SECRET, self.config.redirect_uri, guild)
        for state, challenge in (("", CHALLENGE), ("short", CHALLENGE),
                                 (STATE, "bad"), (STATE, "!" * 43)):
            with self.assertRaises(DiscordProviderError):
                authorization_url(self.config, state=state, code_challenge=challenge)

    def test_full_mock_code_token_user_and_membership(self):
        transport = FakeTransport(good_token(), good_user(), good_member())
        result = authenticate_callback_code(
            self.config, code="synthetic-code", code_verifier=VERIFIER, transport=transport,
        )
        self.assertEqual(result.identity.user_id, USER)
        self.assertEqual(result.membership.nickname, "학생")
        self.assertEqual(result.membership.guild_id, GUILD)
        self.assertEqual(result.tokens.expires_in, 604800)
        self.assertEqual(result.tokens.refresh_token, REFRESH)
        self.assertEqual([call[0:2] for call in transport.calls], [
            ("POST", TOKEN_PATH), ("GET", USER_PATH),
            ("GET", f"{MEMBER_PATH_PREFIX}{GUILD}/member"),
        ])
        token_call, user_call, member_call = transport.calls
        self.assertEqual(token_call[4], 5.0)
        self.assertEqual(token_call[2]["Content-Type"], "application/x-www-form-urlencoded")
        self.assertEqual(token_call[2]["Authorization"], "Basic " + base64.b64encode(
            f"{CLIENT}:{SECRET}".encode("ascii")).decode("ascii"))
        token_body = parse_qs(token_call[3].decode("ascii"))
        self.assertEqual(token_body, {
            "grant_type": ["authorization_code"],
            "code": ["synthetic-code"],
            "redirect_uri": [self.config.redirect_uri],
            "code_verifier": [VERIFIER],
        })
        self.assertEqual(user_call[2]["Authorization"], f"Bearer {ACCESS}")
        self.assertEqual(member_call[2]["Authorization"], f"Bearer {ACCESS}")
        self.assertEqual(transport.responses, [])

    def test_404_membership_absent_but_identification_preserved(self):
        transport = FakeTransport(good_token(), good_user(), HttpResponse(404, "text/plain", b"missing"))
        result = authenticate_callback_code(
            self.config, code="synthetic-code", code_verifier=VERIFIER, transport=transport,
        )
        self.assertIsNone(result.membership)
        self.assertEqual(result.identity.user_id, USER)

    def test_http_failures_never_grant_membership(self):
        for status in (301, 302, 307, 401, 403, 429, 500, 502, 503):
            for step in range(3):
                with self.subTest(status=status, step=step):
                    responses = [good_token(), good_user(), good_member()]
                    responses[step] = HttpResponse(status, "text/plain", b"upstream-error")
                    transport = FakeTransport(*responses)
                    with self.assertRaisesRegex(DiscordProviderError, "discord_remote_rejected"):
                        authenticate_callback_code(
                            self.config, code="synthetic-code",
                            code_verifier=VERIFIER, transport=transport,
                        )

    def test_unexpected_token_scopes_and_invalid_json_fail_closed(self):
        cases = (
            {"scope": "identify"},
            {"scope": "identify guilds.members.read email"},
            {"scope": "guilds.members.read"},
            {"token_type": "Bot"},
            {"access_token": ""},
            {"refresh_token": "\r\n"},
            {"expires_in": 0},
            {"expires_in": True},
            {"expires_in": "604800"},
        )
        for change in cases:
            payload = json.loads(good_token().body)
            payload.update(change)
            with self.subTest(change=change), self.assertRaises(DiscordProviderError):
                exchange_code(self.config, code="code", code_verifier=VERIFIER,
                              transport=FakeTransport(json_response(payload)))
        invalid = (
            HttpResponse(200, "text/html", b"<html>"),
            HttpResponse(200, "application/json", b"{broken"),
            HttpResponse(200, "application/json", b'{"access_token":"a","access_token":"b"}'),
            HttpResponse(200, "application/json", b"[]"),
            HttpResponse(200, "application/json", b"\xff"),
            HttpResponse(200, "application/json", b"x" * (MAX_RESPONSE_BYTES + 1)),
        )
        for result in invalid:
            with self.subTest(data=result.content_type), self.assertRaises(DiscordProviderError):
                exchange_code(self.config, code="code", code_verifier=VERIFIER,
                              transport=FakeTransport(result))

    def test_bad_user_shape_and_email_not_accepted(self):
        for payload in (
            {"id": "1/2", "username": "test"},
            {"id": USER},
            {"id": USER, "username": "test", "email": "unrequested@example.invalid"},
            {"id": USER, "username": "\r\n"},
        ):
            with self.subTest(payload=payload), self.assertRaises(DiscordProviderError):
                get_current_user(ACCESS, transport=FakeTransport(json_response(payload)))

    def test_member_requires_coherent_response_and_rejects_pending(self):
        for payload in (
            {},
            {"roles": "not-array", "joined_at": "2026-11-01"},
            {"roles": ["../other"], "joined_at": "2026-11-01"},
            {"roles": [], "joined_at": None},
            {"roles": [], "joined_at": "2026-11-01", "user": {"id": "123"}},
            {"roles": [], "joined_at": "2026-11-01", "pending": True},
            {"roles": [], "joined_at": "2026-11-01", "pending": 0},
        ):
            with self.subTest(payload=payload), self.assertRaises(DiscordProviderError):
                get_guild_membership(ACCESS, GUILD, user_id=USER,
                                     transport=FakeTransport(json_response(payload)))

    def test_exception_repr_and_status_do_not_reveal_tokens(self):
        transport = FakeTransport(RuntimeError(f"secret {ACCESS} {SECRET} {REFRESH}"))
        with self.assertRaises(DiscordProviderError) as raised:
            exchange_code(self.config, code="fake-code", code_verifier=VERIFIER, transport=transport)
        self.assertEqual(str(raised.exception), "discord_transport_failed")
        token = exchange_code(self.config, code="fake-code", code_verifier=VERIFIER,
                              transport=FakeTransport(good_token()))
        full = authenticate_callback_code(
            self.config, code="fake-code", code_verifier=VERIFIER,
            transport=FakeTransport(good_token(), good_user(), good_member()))
        for value in (str(raised.exception), repr(self.config), repr(token), repr(full)):
            self.assertNotIn(ACCESS, value)
            self.assertNotIn(REFRESH, value)
            self.assertNotIn(SECRET, value)

    def test_validations_happen_before_any_transport_call(self):
        transport = FakeTransport()
        for code, verifier in (("", VERIFIER), ("\nsecret", VERIFIER),
                               ("code", "short"), ("code", "\n" * 43)):
            with self.assertRaises(DiscordProviderError):
                exchange_code(self.config, code=code, code_verifier=verifier,
                              transport=transport)
        with self.assertRaises(DiscordProviderError):
            get_guild_membership(ACCESS, "../127.0.0.1", user_id=USER,
                                 transport=transport)
        self.assertEqual(transport.calls, [])

    def test_hardcoded_transport_path_allowlist(self):
        for method, path in (
            ("GET", "https://evil.invalid/"),
            ("GET", f"{MEMBER_PATH_PREFIX}../other/member"),
            ("GET", f"{MEMBER_PATH_PREFIX}{GUILD}/member?next=evil"),
            ("POST", f"{MEMBER_PATH_PREFIX}{GUILD}/member"),
            ("GET", TOKEN_PATH),
            ("DELETE", USER_PATH),
        ):
            with self.subTest(method=method, path=path):
                self.assertFalse(_allowed(method, path))
        self.assertTrue(_allowed("POST", TOKEN_PATH))
        self.assertTrue(_allowed("GET", USER_PATH))
        self.assertTrue(_allowed("GET", f"{MEMBER_PATH_PREFIX}{GUILD}/member"))
        with mock.patch("discord_provider.http.client.HTTPSConnection") as factory:
            with self.assertRaisesRegex(DiscordProviderError, "discord_endpoint_not_allowed"):
                _https_transport("GET", "https://evil.invalid/", {}, None, 2.5)
            factory.assert_not_called()

    def test_timeout_validation_and_ssl_no_redirect(self):
        for timeout in (0, -1, 11, True, float("nan"), "5"):
            with self.subTest(timeout=timeout), self.assertRaises(DiscordProviderError):
                get_current_user(ACCESS, transport=FakeTransport(good_user()), timeout=timeout)

        class MockHTTPResponse:
            status = 302

            def getheader(self, name, default=None):
                return {"Content-Type": "text/html", "Location": "https://evil.invalid/"}.get(
                    name, default)

            def read(self, size):
                self_test.assertEqual(size, MAX_RESPONSE_BYTES + 1)
                return b"redirect"

        self_test = self
        connection = mock.Mock()
        connection.getresponse.return_value = MockHTTPResponse()
        with mock.patch("discord_provider.http.client.HTTPSConnection", return_value=connection) as factory:
            response = _https_transport("GET", USER_PATH, {}, None, 2.5)
        self.assertEqual(response.status, 302)
        self.assertEqual(factory.call_args.args[0:2], ("discord.com", 443))
        self.assertEqual(factory.call_args.kwargs["timeout"], 2.5)
        context = factory.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        connection.request.assert_called_once_with("GET", USER_PATH, body=None, headers={})
        connection.close.assert_called_once()

    def test_https_content_length_rejects_oversize_before_body_read(self):
        response = mock.Mock()
        response.getheader.side_effect = lambda name, default=None: (
            str(MAX_RESPONSE_BYTES + 1) if name == "Content-Length" else default)
        connection = mock.Mock()
        connection.getresponse.return_value = response
        with mock.patch("discord_provider.http.client.HTTPSConnection", return_value=connection):
            with self.assertRaisesRegex(DiscordProviderError, "discord_response_too_large"):
                _https_transport("GET", USER_PATH, {}, None, 3.0)
        response.read.assert_not_called()
        connection.close.assert_called_once()

    def test_https_read_limit_rejects_unannounced_large_response(self):
        response = mock.Mock()
        response.getheader.side_effect = lambda name, default=None: default
        response.read.return_value = b"x" * (MAX_RESPONSE_BYTES + 1)
        connection = mock.Mock()
        connection.getresponse.return_value = response
        with mock.patch("discord_provider.http.client.HTTPSConnection", return_value=connection):
            with self.assertRaisesRegex(DiscordProviderError, "discord_response_too_large"):
                _https_transport("GET", USER_PATH, {}, None, 3.0)
        response.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)
        connection.close.assert_called_once()

    def test_ssl_context_failure_is_redacted(self):
        with mock.patch("discord_provider.ssl.create_default_context",
                        side_effect=OSError(f"private certificate {SECRET}")):
            with self.assertRaisesRegex(DiscordProviderError, "discord_transport_failed") as result:
                _https_transport("GET", USER_PATH, {}, None, 3.0)
        self.assertNotIn(SECRET, str(result.exception))


if __name__ == "__main__":
    import unittest
    unittest.main()
