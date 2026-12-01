"""실제 SQLite 트랜잭션·Django Session/CSRF와 합성 작품·신고 연결 계약.

기존 origin_probe의 Django 설정과 섞이지 않도록 격리 subprocess에서 1회 실행한다.
실제 Discord/API·외부 DNS·기존 DB·Cloudflare는 호출하지 않는다.
"""

import json
from pathlib import Path
import subprocess
import sys

import pytest


CHECKS = (
    "consent_first_create",
    "policy_once_and_duplicate_url",
    "work_input_boundaries",
    "work_whitespace_length_boundaries",
    "failed_url_check_closed",
    "post_requires_auth_membership",
    "revoked_and_upstream_denied",
    "csrf_and_origin_denied",
    "owner_only_edit",
    "nonowner_check_before_url_validation",
    "hidden_edit_and_url_revision",
    "owner_delete_after_guild_departure",
    "owner_delete_rejects_other",
    "deleted_id_never_reassigned",
    "public_catalog_no_secrets",
    "visitor_cookie_flags_and_csrf",
    "report_requires_csrf",
    "report_requires_cookie",
    "anonymous_report_dedupe_24h",
    "different_visitor_and_work",
    "report_cookie_tamper_expiry",
    "report_signature_nonascii_safe",
    "report_hidden_and_reason_rejected",
    "report_concurrent_20_single_accept",
    "report_dedupe_cleanup",
    "mock_discord_transport_only",
)


@pytest.fixture(scope="module")
def cases():
    result = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--isolated-product"],
        text=True, capture_output=True, timeout=45, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("check", CHECKS)
def test_local_product_boundaries(cases, check):
    assert cases[check], f"로컬 합성 계약 실패: {check}"


def isolated_product():
    from concurrent.futures import ThreadPoolExecutor
    import os
    import tempfile
    import threading

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root.parent / "sp-06"))

    import django
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connections
    from django.test import Client
    from discord_provider import DiscordConfig, HttpResponse as ProviderResponse
    from django_oauth import DiscordDjangoOAuth, _AUTH
    from local_product import LocalProductViews, SyntheticStore, COOKIE_NAME
    from normalize_url import normalize_url

    host = "api.example.invalid"
    origin = f"https://{host}"
    first_user = "111111111111111111"
    second_user = "222222222222222222"
    clock = [1000]
    status = {"membership": "member", "calls": 0}

    with tempfile.TemporaryDirectory(prefix="sp05-products-") as directory:
        settings.configure(
            SECRET_KEY="sp05-isolated-only-local-fixture-key",
            DEBUG=False, ALLOWED_HOSTS=[host], ROOT_URLCONF=__name__,
            INSTALLED_APPS=["django.contrib.sessions"],
            DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3",
                                   "NAME": str(Path(directory) / "session.sqlite3")}},
            MIDDLEWARE=["django.contrib.sessions.middleware.SessionMiddleware",
                        "django.middleware.csrf.CsrfViewMiddleware"],
            SESSION_ENGINE="django.contrib.sessions.backends.db",
            SESSION_COOKIE_AGE=1800, SESSION_SAVE_EVERY_REQUEST=False,
            SESSION_EXPIRE_AT_BROWSER_CLOSE=True, SESSION_COOKIE_SECURE=True,
            SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
            CSRF_COOKIE_SECURE=True, CSRF_COOKIE_HTTPONLY=True,
            CSRF_COOKIE_SAMESITE="Lax", CSRF_TRUSTED_ORIGINS=[], USE_TZ=True,
        )
        django.setup()
        call_command("migrate", verbosity=0, interactive=False)

        def transport(method, route, headers, body, timeout):
            status["calls"] += 1
            assert method == "GET" and route.endswith("/member")
            mode = status["membership"]
            if mode == "gone":
                return ProviderResponse(404, "text/plain", b"gone")
            if mode == "failed":
                return ProviderResponse(429, "text/plain", b"limited")
            # ID를 본문에 넣지 않는 Discord guild membership 형식을 모의한다.
            user_id = second_user if status["membership"] == "second" else first_user
            return ProviderResponse(200, "application/json", json.dumps({
                "user": {"id": user_id}, "joined_at": "2026-12-01T00:00:00+00:00",
                "pending": False, "roles": [], "nick": "합성 학생",
            }).encode())

        config = DiscordConfig("123456789012345678", "synthetic-secret",
                               origin + "/auth/callback/", "987654321098765432")
        oauth = DiscordDjangoOAuth(config, transport=transport,
                                    registration_allowed=lambda _id: True,
                                    clock=lambda: clock[0])
        store = SyntheticStore(Path(directory) / "products.sqlite3")
        fixture = LocalProductViews(oauth=oauth, store=store, verify_url=normalize_url,
                                     clock=lambda: clock[0])
        global urlpatterns
        urlpatterns = oauth.urls() + fixture.urls()

        def browser(user_id=None):
            client = Client(enforce_csrf_checks=True, HTTP_HOST=host)
            if user_id:
                session = client.session
                session[_AUTH] = {
                    "discord_id": user_id, "access_token": "isolated-access-only",
                    "token_expires_at": 1_000_000, "last_interaction": clock[0],
                }
                session.save()
                client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key
            token = client.get("/auth/csrf/", secure=True).content.decode("ascii")
            return client, token

        def post(client, token, url, data=None, **kwargs):
            origin_header = kwargs.pop("origin", origin)
            csrf = kwargs.pop("csrf", True)
            arguments = dict(secure=True, HTTP_ORIGIN=origin_header)
            if csrf:
                arguments["HTTP_X_CSRFTOKEN"] = token
            arguments.update(kwargs)
            return client.post(url, data or {}, **arguments)

        def row(work_id):
            with store._connection() as conn:
                return conn.execute("SELECT * FROM works WHERE id=?", (work_id,)).fetchone()

        owner, csrf = browser(first_user)
        other, other_csrf = browser(second_user)
        anonymous, anonymous_csrf = browser()
        data = {"name": "첫 번째", "description": "", "url": "https://example.invalid/",
                "agree_policy": "yes"}
        no_consent = post(owner, csrf, "/works/", {**data, "agree_policy": "no"})
        created = post(owner, csrf, "/works/", data)
        work_id = created.json()["id"]
        consent_first = (no_consent.status_code == 403 and created.status_code == 202
                         and created.json()["publication"] == "pending")
        second = post(owner, csrf, "/works/", {"name": "다른 작품", "url": "https://demo.invalid/"})
        second_id = second.json()["id"]
        duplicate = post(owner, csrf, "/works/", {**data, "url": "https://EXAMPLE.invalid:443"})
        policy_and_dupe = second.status_code == 202 and duplicate.status_code == 409

        boundary = post(owner, csrf, "/works/",
                        {"name": "가" * 50, "description": "나" * 100,
                         "url": "https://length.invalid/"})
        too_long_name = post(owner, csrf, "/works/",
                             {"name": "가" * 51, "url": "https://too-long.invalid/"})
        too_long_description = post(owner, csrf, "/works/",
            {"name": "정상", "description": "나" * 101, "url": "https://too-long.invalid/"})
        from django.http import QueryDict
        duplicate_form = QueryDict(mutable=True)
        duplicate_form.appendlist("name", "정상")
        duplicate_form.appendlist("name", "다른 이름")
        duplicate_form["url"] = "https://form.invalid/"
        duplicated_field = post(owner, csrf, "/works/", duplicate_form.urlencode(),
                                content_type="application/x-www-form-urlencoded")
        padded = post(owner, csrf, "/works/",
            {"name": " " * 1000 + "a", "url": "https://spaces.invalid/"})
        padded_51 = post(owner, csrf, "/works/",
            {"name": " " * 50 + "a", "url": "https://spaces.invalid/"})
        whitespace_50 = post(owner, csrf, "/works/",
            {"name": " " * 49 + "a", "url": "https://spaces.invalid/"})
        field_bounds = (boundary.status_code == 202 and too_long_name.status_code == 400
                        and too_long_description.status_code == 400 and duplicated_field.status_code == 400)
        if boundary.status_code == 202:
            store.delete_owned(owner_id=first_user, work_id=boundary.json()["id"])
        if whitespace_50.status_code == 202:
            stored_whitespace = row(whitespace_50.json()["id"])
            store.delete_owned(owner_id=first_user, work_id=whitespace_50.json()["id"])
        else:
            stored_whitespace = None
        padded_result = (padded.status_code == 400 and padded_51.status_code == 400
                         and whitespace_50.status_code == 202 and stored_whitespace is not None
                         and len(stored_whitespace["name"]) == 50)

        fixture.verify_url = None
        unavailable = post(owner, csrf, "/works/", {**data, "url": "https://new.invalid/"})
        fixture.verify_url = normalize_url
        malformed = post(owner, csrf, "/works/", {**data, "url": "http://localhost/"})
        closed = unavailable.status_code == 503 and malformed.status_code == 400

        no_auth = post(anonymous, anonymous_csrf, "/works/", data)
        status["membership"] = "second"
        other_attempt = post(other, other_csrf, f"/works/{work_id}/edit/",
                             {"name": "절도", "url": "https://demo.invalid/"})
        rejected_other = other_attempt.status_code == 403 and row(work_id)["name"] == "첫 번째"
        fixture.verify_url = lambda _: (_ for _ in ()).throw(RuntimeError("must not run"))
        other_without_probe = post(other, other_csrf, f"/works/{work_id}/edit/",
                                   {"name": "절도", "url": "https://example.invalid/"})
        fixture.verify_url = normalize_url
        status["membership"] = "gone"
        revoked = post(owner, csrf, f"/works/{work_id}/edit/", data)
        status["membership"] = "failed"
        upstream = post(owner, csrf, f"/works/{work_id}/edit/", data)
        status["membership"] = "member"
        bad_csrf = post(owner, csrf, f"/works/{work_id}/edit/", data, csrf=False)
        bad_origin = post(owner, csrf, f"/works/{work_id}/edit/", data,
                          origin="https://gallery.pages.dev")

        before = row(work_id)
        changed = post(owner, csrf, f"/works/{work_id}/edit/",
                       {"name": "변경 후", "description": "소개", "url": "https://new.invalid/path"})
        after = row(work_id)
        with store._connection() as conn:
            conn.execute("UPDATE works SET visible=0,recommended=1 WHERE id=?", (second_id,))
        hidden = post(owner, csrf, f"/works/{second_id}/edit/",
                      {"name": "숨김 수정", "url": "https://changed.invalid/"})
        hidden_after = row(second_id)

        catalog = owner.get("/public/sp05-catalog.json", secure=True)
        catalog_content = catalog.content.decode("utf-8")
        public_ok = (catalog.status_code == 200 and len(catalog.json()["works"]) == 1
                     and all(secret not in catalog_content for secret in
                             [first_user, "isolated-access", "visitor_digest", "recommended", "report_dedupe"]))

        start_report = anonymous.get(f"/works/{work_id}/report/", secure=True)
        cookie = anonymous.cookies[COOKIE_NAME]
        report_cookie = (start_report.status_code == 200 and cookie["secure"]
                         and cookie["httponly"] and cookie["samesite"] == "Lax"
                         and cookie["max-age"] == 604800)
        report_path = f"/works/{work_id}/report/"
        report_no_csrf = post(anonymous, anonymous_csrf, report_path,
                              {"reason": "malicious"}, csrf=False)
        unissued, unissued_csrf = browser()
        report_no_cookie = post(unissued, unissued_csrf, report_path, {"reason": "malicious"})
        submitted = post(anonymous, anonymous_csrf, report_path, {"reason": "malicious"})
        repeated = post(anonymous, anonymous_csrf, report_path, {"reason": "other"})
        different_work_id = store.create(
            owner_id=first_user, nickname="합성 학생", name="신고용", description="",
            navigation_url="https://report.invalid/", url_key="https://report.invalid/",
            agreed=True, now=clock[0],
        )
        another_work = post(anonymous, anonymous_csrf,
                            f"/works/{different_work_id}/report/", {"reason": "other"})
        new_visitor, new_csrf = browser()
        new_visitor.get(report_path, secure=True)
        new_visitor_report = post(new_visitor, new_csrf, report_path, {"reason": "other"})
        with store._connection() as conn:
            count_first = conn.execute("SELECT COUNT(*) FROM reports WHERE work_id=?",
                                       (work_id,)).fetchone()[0]

        forged, forged_csrf = browser()
        forged.cookies[COOKIE_NAME] = anonymous.cookies[COOKIE_NAME].value + "bad"
        tampered = post(forged, forged_csrf, report_path, {"reason": "other"})
        signature_parts = anonymous.cookies[COOKIE_NAME].value.rsplit(".", 1)
        forged.cookies[COOKIE_NAME] = signature_parts[0] + ".é" + signature_parts[1][1:]
        invalid_sig_cookie = forged.cookies[COOKIE_NAME].value
        non_ascii_sig_post = post(forged, forged_csrf, report_path, {"reason": "other"})
        non_ascii_sig_get = forged.get(report_path, secure=True)
        renewed_cookie = forged.cookies[COOKIE_NAME].value
        # 실제 WSGI가 허용하지 않는 Unicode Cookie는 인코딩 전 파서만 검사한다.
        non_ascii_rejected = fixture._cookie_parts("v1.1000." + ("가" * 24) + ".abcd", clock[0]) is None
        clock[0] += 86400
        exact_boundary = post(anonymous, anonymous_csrf, report_path, {"reason": "other"})
        clock[0] += 6 * 86400
        expired_cookie = post(anonymous, anonymous_csrf, report_path, {"reason": "other"})
        refreshed = anonymous.get(report_path, secure=True)
        new_cookie = anonymous.cookies[COOKIE_NAME].value
        hidden_report = post(anonymous, anonymous_csrf,
                             f"/works/{second_id}/report/", {"reason": "other"})
        invalid_reason = post(anonymous, anonymous_csrf, report_path, {"reason": "invalid"})

        # 별도 새 파일 연결에서 같은 방문자 20건을 한 시각에 병렬 경합시킨다.
        concurrency_id = store.create(
            owner_id=first_user, nickname="합성 학생", name="동시 신고", description="",
            navigation_url="https://concurrent.invalid/", url_key="https://concurrent.invalid/",
            agreed=True, now=clock[0],
        )
        barrier = threading.Barrier(20)

        def race(_):
            barrier.wait(timeout=10)
            try:
                store.report(work_id=concurrency_id, visitor_digest="synthetic-visitor-key",
                             reason="other", now=clock[0])
                return 202
            except Exception as error:
                from local_product import ProductRejected
                return error.status if isinstance(error, ProductRejected) else -1

        with ThreadPoolExecutor(max_workers=20) as executor:
            statuses = list(executor.map(race, range(20)))
        with store._connection() as conn:
            reports_count = conn.execute("SELECT COUNT(*) FROM reports WHERE work_id=?",
                                         (concurrency_id,)).fetchone()[0]
        purged = store.purge_expired_dedupe(now=clock[0] + 86400)
        with store._connection() as conn:
            left = conn.execute("SELECT COUNT(*) FROM report_dedupe").fetchone()[0]

        # 쿠키 7일 경계 시험 뒤에는 새 합성 로그인 시간대로 복귀해
        # 탈퇴한 소유자의 삭제권과 타인 차단을 별도로 검증한다.
        clock[0] = 1000
        status["membership"] = "gone"
        another_delete = post(other, other_csrf, f"/works/{work_id}/delete/")
        owner_delete = post(owner, csrf, f"/works/{work_id}/delete/")
        # 외부에 이미 배포된 숫자 ID는 삭제 후에도 영원히 다른 작품에 재사용하지 않는다.
        # 마지막 행 A 삭제 → 소유자가 다른 B 등록 → 오래된 A 신고/수정/삭제 요청 거절.
        store.delete_owned(owner_id=first_user, work_id=concurrency_id)
        replacement_id = store.create(
            owner_id=second_user, nickname="합성 다른 학생", name="교체된 작품", description="",
            navigation_url="https://replacement.invalid/", url_key="https://replacement.invalid/",
            agreed=True, now=clock[0],
        )
        stale_anon, stale_csrf = browser()
        stale_anon.get(f"/works/{different_work_id}/report/", secure=True)
        stale_report_get = stale_anon.get(f"/works/{concurrency_id}/report/", secure=True)
        stale_report_post = post(stale_anon, stale_csrf,
                                 f"/works/{concurrency_id}/report/", {"reason": "other"})
        status["membership"] = "member"
        stale_edit = post(owner, csrf, f"/works/{concurrency_id}/edit/", data)
        stale_delete = post(owner, csrf, f"/works/{concurrency_id}/delete/")
        safe_replacement = (replacement_id > concurrency_id and row(replacement_id)["owner_id"] == second_user
                            and stale_report_get.status_code == 404
                            and stale_report_post.status_code == 404
                            and stale_edit.status_code == 404 and stale_delete.status_code == 404
                            and row(replacement_id)["name"] == "교체된 작품")
        results = {
            "consent_first_create": consent_first,
            "policy_once_and_duplicate_url": policy_and_dupe,
            "work_input_boundaries": field_bounds,
            "work_whitespace_length_boundaries": padded_result,
            "failed_url_check_closed": closed,
            "post_requires_auth_membership": no_auth.status_code == 401 and rejected_other,
            "revoked_and_upstream_denied": revoked.status_code == 403 and upstream.status_code == 503,
            "csrf_and_origin_denied": bad_csrf.status_code == 403 and bad_origin.status_code == 403,
            "owner_only_edit": (changed.status_code == 202 and after["owner_id"] == first_user
                                and after["nickname"] == before["nickname"]
                                and after["created_at"] == before["created_at"]),
            "nonowner_check_before_url_validation": other_without_probe.status_code == 403,
            "hidden_edit_and_url_revision": (hidden.status_code == 202
                and hidden_after["visible"] == 0 and hidden_after["recommended"] == 0
                and hidden_after["revision"] == 2 and after["revision"] == 2),
            "owner_delete_after_guild_departure": owner_delete.status_code == 202 and row(work_id) is None,
            "owner_delete_rejects_other": another_delete.status_code == 403,
            "deleted_id_never_reassigned": safe_replacement,
            "public_catalog_no_secrets": public_ok,
            "visitor_cookie_flags_and_csrf": report_cookie,
            "report_requires_csrf": report_no_csrf.status_code == 403,
            "report_requires_cookie": report_no_cookie.status_code == 403,
            "anonymous_report_dedupe_24h": (submitted.status_code == 202
                and repeated.status_code == 409 and exact_boundary.status_code == 202),
            "different_visitor_and_work": (another_work.status_code == 202
                and new_visitor_report.status_code == 202 and count_first == 2),
            "report_cookie_tamper_expiry": (tampered.status_code == 403
                and non_ascii_rejected and expired_cookie.status_code == 403
                and refreshed.status_code == 200
                and new_cookie != cookie.value),
            "report_signature_nonascii_safe": (non_ascii_sig_post.status_code == 403
                and non_ascii_sig_get.status_code == 200
                and renewed_cookie != invalid_sig_cookie
                and fixture._cookie_parts(renewed_cookie, clock[0]) is not None),
            "report_hidden_and_reason_rejected": (hidden_report.status_code == 404
                and invalid_reason.status_code == 400),
            "report_concurrent_20_single_accept": (statuses.count(202) == 1
                and statuses.count(409) == 19 and reports_count == 1),
            "report_dedupe_cleanup": purged >= 1 and left == 0,
            "mock_discord_transport_only": status["calls"] > 0,
        }
        print(json.dumps(results, sort_keys=True))
        connections.close_all()


if __name__ == "__main__" and sys.argv[1:] == ["--isolated-product"]:
    isolated_product()
