"""제품 미연결 Django 콜백·세션·가입 확인의 독립 HTTP 요청 계약.

실제 인터넷/Discord 호출은 모두 모의 전송으로 대체한다. Django SessionMiddleware
실환경의 DB 영속성과 여러 노드의 원자 nonce 저장은 이 계약의 시험 대상이 아니다.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
from urllib.parse import parse_qs, urlsplit
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_previous_settings_module = os.environ.get("DJANGO_SETTINGS_MODULE")
os.environ["DJANGO_SETTINGS_MODULE"] = "origin_probe"

try:
    import django
    django.setup()
finally:
    if _previous_settings_module is None:
        os.environ.pop("DJANGO_SETTINGS_MODULE", None)
    else:
        os.environ["DJANGO_SETTINGS_MODULE"] = _previous_settings_module

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from discord_provider import DiscordConfig, HttpResponse as ProviderResponse
from django_oauth import DiscordDjangoOAuth, _AUTH, _PENDING, STATE_LIFETIME_SECONDS


CLIENT = "123456789012345678"
GUILD = "987654321098765432"
USER = "111111111111111111"
HOST = "api.example.invalid"
ORIGIN = f"https://{HOST}"
CALLBACK = f"{ORIGIN}/auth/callback/"
ACCESS = "synthetic-only-access-token"
SECRET = "synthetic-only-client-secret"
CONFIG = DiscordConfig(CLIENT, SECRET, CALLBACK, GUILD)
TEST_SETTINGS = {
    "ALLOWED_HOSTS": [HOST],
    "SESSION_ENGINE": "django.contrib.sessions.backends.db",
    "SESSION_EXPIRE_AT_BROWSER_CLOSE": True,
    "SESSION_COOKIE_AGE": 1800,
    "SESSION_SAVE_EVERY_REQUEST": False,
    "SESSION_COOKIE_SECURE": True,
    "SESSION_COOKIE_HTTPONLY": True,
    "SESSION_COOKIE_SAMESITE": "Lax",
    "CSRF_COOKIE_SECURE": True,
    "CSRF_COOKIE_HTTPONLY": True,
    "CSRF_COOKIE_SAMESITE": "Lax",
    "CSRF_TRUSTED_ORIGINS": [],
    "DEBUG": False,
}


class Session(dict):
    def __init__(self, initial=None):
        super().__init__(initial or {})
        self.rotations = 0
        self.flushed = 0
        self.expiry = None
        self.modified = False

    def cycle_key(self):
        self.rotations += 1

    def flush(self):
        self.clear()
        self.flushed += 1

    def set_expiry(self, expires):
        self.expiry = expires


class AtomicNonce:
    """동일 키에 대해 잠금으로 원자 claim을 모사하는 독립 계약 검증 도구."""
    def __init__(self):
        self.claimed = set()
        self.lock = threading.Lock()
        self.calls = []

    def __call__(self, digest: str, expires_at: int):
        with self.lock:
            self.calls.append((digest, expires_at))
            if digest in self.claimed:
                return False
            self.claimed.add(digest)
            return True


def payload(value, *, status=200):
    return ProviderResponse(status, "application/json", json.dumps(value).encode("utf-8"))


def token():
    return payload({
        "access_token": ACCESS,
        "refresh_token": "never-saved-refresh",
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": "identify guilds.members.read",
    })


def user():
    return payload({"id": USER, "username": "student"})


def member():
    return payload({
        "roles": [], "joined_at": "2026-11-30T00:00:00+00:00",
        "user": {"id": USER}, "nick": "수강생", "pending": False,
    })


class Transport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, path, headers, body, timeout):
        self.calls.append((method, path, headers, body, timeout))
        if not self.responses:
            raise AssertionError("unexpected Discord mock call")
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


@override_settings(**TEST_SETTINGS)
class CallbackIntegrationTests(SimpleTestCase):
    def setUp(self):
        self.requests = RequestFactory()
        self.clock = [1000]
        self.nonce = AtomicNonce()
        self.transport = Transport(token(), user(), member())
        self.permitted = []
        self.oauth = DiscordDjangoOAuth(
            CONFIG, clock=lambda: self.clock[0], transport=self.transport,
            nonce_claim=self.nonce, registration_allowed=self.allow_registration,
        )
        self.session = Session()
        self.saved_csrf = None
        self.csrf_cookie = None

    def allow_registration(self, user_id):
        self.permitted.append(user_id)
        return True

    def request(self, method, route, *, session=None, secure=True, origin=ORIGIN,
                host=HOST, data=None, csrf=True, **headers):
        options = dict(secure=secure, HTTP_HOST=host, **headers)
        if origin is not None:
            options["HTTP_ORIGIN"] = origin
        builder = getattr(self.requests, method.lower())
        request = builder(route, data=data or {}, **options)
        request.session = self.session if session is None else session
        if csrf and self.saved_csrf is not None:
            request.COOKIES["csrftoken"] = self.csrf_cookie
            request.META["HTTP_X_CSRFTOKEN"] = self.saved_csrf
        return request

    def prepare_csrf(self):
        request = self.request("get", "/auth/csrf/")
        response = self.oauth.csrf(request)
        self.assertEqual(response.status_code, 200)
        self.saved_csrf = response.content.decode("ascii")
        self.csrf_cookie = request.META["CSRF_COOKIE"]

    def start(self):
        self.prepare_csrf()
        response = self.oauth.urls()[1].callback(
            self.request("post", "/auth/start/", data={"return_to": "/manage/"}))
        self.assertEqual(response.status_code, 302)
        return response

    def callback(self, *, code="only-in-mock", state=None, iss="https://discord.com",
                 session=None, route=None):
        expected = self.session[_PENDING]["state"] if state is None else state
        uri = route or f"/auth/callback/?code={code}&state={expected}&iss={iss}"
        return self.oauth.callback(self.request("get", uri, session=session))

    def finish_login(self):
        self.start()
        response = self.callback()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/manage/")
        return response

    def protected(self, *, session=None, origin=ORIGIN, secure=True, method="post"):
        counter = []

        def product_change(request, *, verified_member):
            counter.append((verified_member.discord_id, verified_member.nickname))
            return HttpResponse("saved")

        view = self.oauth.protect_registration(product_change)
        request = self.request(method, "/works/register/", session=session, origin=origin,
                               secure=secure)
        return view(request), counter

    def test_start_requires_origin_csrf_and_tls_before_state_created(self):
        view = self.oauth.urls()[1].callback
        for spec in (
            {"csrf": False},
            {"origin": "https://gallery.pages.dev"},
            {"origin": None},
            {"secure": False},
            {"host": "api.example.invalid.evil.test"},
        ):
            with self.subTest(spec=spec):
                self.prepare_csrf()
                response = view(self.request("post", "/auth/start/", **spec))
                self.assertIn(response.status_code, (403, 400))
                self.assertNotIn(_PENDING, self.session)
        self.assertEqual(self.transport.calls, [])

    def test_start_pkce_challenge_and_callback_success_are_separate(self):
        start = self.start()
        pending = self.session[_PENDING]
        parsed = urlsplit(start["Location"])
        self.assertEqual((parsed.scheme, parsed.netloc, parsed.path),
                         ("https", "discord.com", "/oauth2/authorize"))
        query = parse_qs(parsed.query)
        import base64
        expected_challenge = base64.urlsafe_b64encode(
            hashlib.sha256(pending["verifier"].encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        self.assertEqual(query["code_challenge"], [expected_challenge])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["state"], [pending["state"]])
        self.assertEqual(query["scope"], ["guilds.members.read identify"])
        self.assertEqual(query["redirect_uri"], [CALLBACK])
        self.assertEqual(pending["return_to"], "/manage/")
        self.assertEqual(self.session.expiry, 0)
        self.assertEqual(self.session.rotations, 1)

        finish = self.callback()
        self.assertEqual(finish.status_code, 302)
        self.assertEqual(finish["Location"], "/manage/")
        self.assertNotIn(_PENDING, self.session)
        self.assertEqual(self.session.rotations, 2)
        self.assertEqual(self.session[_AUTH]["discord_id"], USER)
        self.assertEqual(self.session[_AUTH]["access_token"], ACCESS)
        self.assertEqual(self.session[_AUTH]["token_expires_at"], 4600)
        self.assertNotIn("refresh_token", repr(self.session))
        self.assertNotIn("never-saved-refresh", repr(self.session))
        self.assertEqual(len(self.transport.calls), 3)
        self.assertEqual(len(self.nonce.calls), 1)
        self.assertEqual(
            self.nonce.calls[0],
            (hashlib.sha256(pending["state"].encode("ascii")).hexdigest(), 1300),
        )
        for response in (start, finish):
            self.assertEqual(response["Cache-Control"], "no-store, private")
            self.assertEqual(response["Referrer-Policy"], "no-referrer")
            self.assertNotIn(ACCESS, repr(response.items()))

    def test_replay_and_duplicate_callback_do_not_contact_provider(self):
        self.finish_login()
        calls = len(self.transport.calls)
        second = self.oauth.callback(
            self.request("get", "/auth/callback/?code=only-in-mock&state=hello&iss=https://discord.com"))
        self.assertEqual(second.status_code, 400)
        self.assertEqual(len(self.transport.calls), calls)
        self.assertEqual(self.session[_AUTH]["discord_id"], USER)

    def test_wrong_state_does_not_destroy_legitimate_pending_login(self):
        self.start()
        previous = self.session[_PENDING].copy()
        wrong = self.oauth.callback(
            self.request("get", "/auth/callback/?state=wrong&code=x&iss=https://discord.com"))
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(self.session[_PENDING], previous)
        self.assertEqual(self.transport.calls, [])
        correct = self.callback()
        self.assertEqual(correct.status_code, 302)

    def test_corrupt_session_pending_fields_fail_closed(self):
        for invalid in (
            {"verifier": []},
            {"verifier": "short"},
            {"return_to": []},
            {"redirect_uri": "https://other.invalid/auth/callback/"},
            {"started": True},
        ):
            with self.subTest(invalid=invalid):
                self.start()
                self.session[_PENDING].update(invalid)
                response = self.callback()
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(_AUTH, self.session)
                self.assertNotIn(_PENDING, self.session)
        self.assertEqual(self.transport.calls, [])

    def test_concurrent_callbacks_need_atomic_shared_nonce(self):
        self.start()
        pending = self.session[_PENDING].copy()
        fake = Transport(token(), user(), member())
        other_oauth = DiscordDjangoOAuth(CONFIG, nonce_claim=self.nonce,
                                       registration_allowed=self.allow_registration,
                                       transport=fake, clock=lambda: self.clock[0])
        second_session = Session({_PENDING: pending})
        # 병렬 HTTP 요청이 같은 세션 데이터를 읽어도 원자 claim이 한 번만 허용.
        def call(session):
            uri = f"/auth/callback/?code=only-in-mock&state={pending['state']}&iss=https://discord.com"
            return other_oauth.callback(self.request("get", uri, session=session)).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(call, (self.session, second_session)))
        self.assertEqual(sorted(statuses), [302, 400])
        self.assertEqual(len(fake.calls), 3)
        self.assertEqual(len(self.nonce.calls), 2)

    def test_missing_nonce_store_denies_all_callbacks(self):
        self.oauth.nonce_claim = None
        self.start()
        response = self.callback()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(_PENDING, self.session)
        self.assertNotIn(_AUTH, self.session)
        self.assertEqual(self.transport.calls, [])

    def test_nonce_backend_error_or_replay_is_closed(self):
        for store, status in (
            (lambda _digest, _expiry: (_ for _ in ()).throw(RuntimeError(ACCESS)), 503),
            (lambda _digest, _expiry: False, 400),
        ):
            with self.subTest(status=status):
                self.oauth.nonce_claim = store
                self.start()
                result = self.callback()
                self.assertEqual(result.status_code, status)
                self.assertNotIn(_PENDING, self.session)
                self.assertNotIn(_AUTH, self.session)
                self.assertNotIn(ACCESS, result.content.decode())
        self.assertEqual(self.transport.calls, [])

    def test_upstream_token_denial_consumes_state_without_logging_in(self):
        self.transport = Transport(ProviderResponse(429, "text/plain", b"provider-limited"))
        self.oauth.transport = self.transport
        self.start()
        result = self.callback()
        self.assertEqual(result.status_code, 503)
        self.assertNotIn(_PENDING, self.session)
        self.assertNotIn(_AUTH, self.session)
        self.assertEqual(len(self.transport.calls), 1)
        # 교환이 실패했더라도 code·state 재사용으로 다시 시도할 수 없다.
        replay = self.oauth.callback(
            self.request("get", "/auth/callback/?code=only-in-mock&state=x&iss=https://discord.com"))
        self.assertEqual(replay.status_code, 400)
        self.assertEqual(len(self.transport.calls), 1)

    def test_issuer_missing_mismatch_and_poisoned_query_are_rejected(self):
        self.prepare_csrf()
        for params in (
            "code=x&iss=https://discord.com",  # state 누락
            "code=x&state=bad&iss=https://discord.com",
            "code=x&state={state}",  # iss 누락
            "code=x&state={state}&iss=https://discord.com.evil.test",
            "code=x&state={state}&iss=https://discord.com&iss=https://discord.com",
            "code=x&state={state}&iss=https://discord.com&code=y",
            "code=x&state={state}&iss=https://discord.com&next=//evil.test",
            "code=%0Ax&state={state}&iss=https://discord.com",
            "state={state}&iss=https://discord.com&error=access_denied",
            "code=x&state={state}&iss=https://discord.com&error=access_denied",
        ):
            with self.subTest(params=params):
                self.start()
                pending = self.session[_PENDING]
                url = "/auth/callback/?" + params.format(state=pending["state"])
                response = self.oauth.callback(self.request("get", url))
                self.assertEqual(response.status_code, 400)
                if "state={state}" in params:
                    self.assertNotIn(_PENDING, self.session)
                else:
                    self.assertEqual(self.session[_PENDING], pending)
                self.assertNotIn(_AUTH, self.session)
        self.assertEqual(self.transport.calls, [])

    def test_bad_redirect_host_proxy_and_callback_path_denied(self):
        self.start()
        query = f"code=x&state={self.session[_PENDING]['state']}&iss=https://discord.com"
        for spec in (
            {"host": "wrong.example.invalid"},
            {"secure": False, "HTTP_X_FORWARDED_PROTO": "https"},
            {"route": "/auth/callback/extra/?" + query},
        ):
            with self.subTest(spec=spec):
                request = self.request("get", spec.pop("route", "/auth/callback/?" + query),
                                       **spec)
                response = self.oauth.callback(request)
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self.transport.calls, [])

    def test_state_expiration_299_allowed_300_rejected_and_clock_reverse(self):
        for delta in (299, 300, -1):
            with self.subTest(delta=delta):
                self.clock[0] = 1000
                self.start()
                self.clock[0] = 1000 + delta
                result = self.callback()
                self.assertEqual(result.status_code, 302 if delta == 299 else 400)
                if delta == 299:
                    self.assertIn(_AUTH, self.session)
        self.assertEqual(len(self.transport.calls), 3)

    def test_nonmember_can_identify_but_not_register(self):
        self.transport = Transport(token(), user(), ProviderResponse(404, "text/plain", b"none"),
                                   ProviderResponse(404, "text/plain", b"none"))
        self.oauth.transport = self.transport
        self.finish_login()
        result, changes = self.protected()
        self.assertEqual(result.status_code, 403)
        self.assertFalse(changes)
        self.assertEqual(self.permitted, [])

    def test_authorized_registration_checks_live_membership_each_post(self):
        self.transport = Transport(token(), user(), member(), member(),
                                   ProviderResponse(404, "text/plain", b"no membership"))
        self.oauth.transport = self.transport
        self.finish_login()
        first, changed = self.protected()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(changed, [(USER, "수강생")])
        second, changed2 = self.protected()
        self.assertEqual(second.status_code, 403)
        self.assertEqual(changed2, [])
        self.assertEqual(self.permitted, [USER])

    def test_registration_policy_failure_and_missing_policy_are_closed(self):
        self.finish_login()
        self.oauth.registration_allowed = None
        unavailable, changes = self.protected()
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(changes, [])
        self.oauth.registration_allowed = lambda _id: False
        self.transport.responses.append(member())
        banned, changes = self.protected()
        self.assertEqual(banned.status_code, 403)
        self.assertEqual(changes, [])

    def test_member_upstream_429_and_5xx_fail_without_writing(self):
        for status in (401, 403, 429, 500, 503):
            with self.subTest(status=status):
                self.transport = Transport(token(), user(), member(), ProviderResponse(status, "text/plain", b"bad"))
                self.oauth.transport = self.transport
                self.start()
                self.callback()
                result, changes = self.protected()
                self.assertEqual(result.status_code, 503)
                self.assertEqual(changes, [])

    def test_member_transport_exception_is_redacted(self):
        self.transport = Transport(token(), user(), member(),
                                   RuntimeError(f"upstream error {ACCESS} {SECRET}"))
        self.oauth.transport = self.transport
        self.finish_login()
        result, changes = self.protected()
        self.assertEqual(result.status_code, 503)
        self.assertFalse(changes)
        self.assertNotIn(ACCESS, result.content.decode())
        self.assertNotIn(SECRET, result.content.decode())

    def test_29_59_idle_boundary_and_30_00_denial(self):
        self.transport = Transport(token(), user(), member(), member())
        self.oauth.transport = self.transport
        self.finish_login()
        self.clock[0] = 2799
        first, changed = self.protected()
        self.assertEqual(first.status_code, 200)
        self.assertTrue(changed)
        self.assertEqual(self.session[_AUTH]["last_interaction"], 2799)
        self.clock[0] = 4599
        next_one, changes = self.protected()
        self.assertEqual(next_one.status_code, 401)
        self.assertEqual(changes, [])
        self.assertEqual(self.session.flushed, 1)

    def test_30_00_idle_boundary_token_expiry_and_clock_reverse_fail(self):
        for delta, expected in ((1799, 200), (1800, 401), (-1, 401)):
            with self.subTest(delta=delta):
                self.clock[0] = 1000
                self.transport = Transport(token(), user(), member(), member())
                self.oauth.transport = self.transport
                self.finish_login()
                self.clock[0] = 1000 + delta
                response, _ = self.protected()
                self.assertEqual(response.status_code, expected)
        self.clock[0] = 2000
        self.transport = Transport(token(), user(), member())
        self.oauth.transport = self.transport
        self.finish_login()
        self.session[_AUTH]["token_expires_at"] = self.clock[0]
        expired, _ = self.protected()
        self.assertEqual(expired.status_code, 401)

    def test_csrf_polling_does_not_extend_idle(self):
        self.finish_login()
        baseline = self.session[_AUTH]["last_interaction"]
        self.clock[0] = baseline + 1799
        csrf_response = self.oauth.csrf(self.request("get", "/auth/csrf/"))
        self.assertEqual(csrf_response.status_code, 200)
        self.assertEqual(self.session[_AUTH]["last_interaction"], baseline)
        self.clock[0] = baseline + 1800
        result, _ = self.protected()
        self.assertEqual(result.status_code, 401)

    def test_cross_origin_csrf_invalid_method_and_logout(self):
        self.finish_login()
        bad_origin, _ = self.protected(origin="https://gallery.pages.dev")
        self.assertEqual(bad_origin.status_code, 403)
        bad_method, _ = self.protected(method="get")
        self.assertEqual(bad_method.status_code, 405)
        no_csrf = self.request("post", "/works/register/", csrf=False)
        changes = []
        protected = self.oauth.protect_registration(
            lambda request, *, verified_member: changes.append(verified_member))
        rejected = protected(no_csrf)
        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(changes, [])
        logout = self.oauth.urls()[3].callback(
            self.request("post", "/auth/logout/"))
        self.assertEqual(logout.status_code, 204)
        self.assertEqual(self.session.flushed, 1)
        self.assertNotIn(_AUTH, self.session)
        after, _ = self.protected()
        self.assertEqual(after.status_code, 401)

    def test_config_preflight_fail_closed_instead_of_fake_success(self):
        self.prepare_csrf()
        for incorrect in (
            {"SESSION_ENGINE": "django.contrib.sessions.backends.signed_cookies"},
            {"SESSION_COOKIE_SECURE": False},
            {"SESSION_COOKIE_SAMESITE": "None"},
            {"CSRF_COOKIE_SECURE": False},
            {"SESSION_COOKIE_AGE": 3600},
            {"SESSION_EXPIRE_AT_BROWSER_CLOSE": False},
        ):
            with self.subTest(incorrect=incorrect), override_settings(**incorrect):
                response = self.oauth.urls()[1].callback(
                    self.request("post", "/auth/start/"))
                self.assertEqual(response.status_code, 503)
                self.assertNotIn(_PENDING, self.session)
        self.assertEqual(self.transport.calls, [])

    def test_authorize_start_rejects_external_return(self):
        self.prepare_csrf()
        for value in ("//evil.test/", "https://evil.test/", "/admin/", "/manage/?next=//evil.test"):
            with self.subTest(value=value):
                response = self.oauth.urls()[1].callback(
                    self.request("post", "/auth/start/", data={"return_to": value}))
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(_PENDING, self.session)
