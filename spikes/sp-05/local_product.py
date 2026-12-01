"""SP-05 로컬 합성 제품 계약. 운영 Django 앱·DB·공개 발행에는 연결하지 않는다.

DiscordDjangoOAuth 권한 검증과 별도 SQLite 소유권/신고 제약의 연결 검증용이다.
실제 외부 URL 접속 검사는 주입된 검증기에 위임하며 미제공 시 등록을 거부한다.
실제 이미지·공개 CDN·안전 삭제·계정 탈퇴 정책은 이 모형의 범위 밖이다.
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import math
from pathlib import Path
import re
import secrets
import sqlite3
import time
from typing import Callable

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie

from django_oauth import DiscordDjangoOAuth, _Denied


VISITOR_SECONDS = 7 * 86400
REPORT_SECONDS = 86400
COOKIE_NAME = "sp05_visitor"
REASONS = frozenset({"malicious", "inappropriate", "unreachable", "other"})


class ProductRejected(Exception):
    """제품 표준 HTTP 오류만 보유하며 외부 예외·개인정보는 노출하지 않는다."""

    def __init__(self, status: int):
        self.status = status
        super().__init__("product_request_rejected")


class SyntheticStore:
    """단일 일회용 파일 SQLite에 연결하는 합성 CRUD·원자 신고 계약."""

    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        with self._connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS works (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    navigation_url TEXT NOT NULL,
                    url_key TEXT NOT NULL UNIQUE,
                    nickname TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1,
                    visible INTEGER NOT NULL DEFAULT 1,
                    recommended INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS policy_consent (
                    owner_id TEXT PRIMARY KEY,
                    agreed_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY,
                    work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
                    reason TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                );
                CREATE TABLE IF NOT EXISTS report_dedupe (
                    work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
                    visitor_digest TEXT NOT NULL,
                    reported_at INTEGER NOT NULL,
                    PRIMARY KEY (work_id, visitor_digest)
                );
            """)

    @contextmanager
    def _connection(self):
        conn = sqlite3.connect(str(self.database_path), timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _text(name: str, description: str) -> None:
        if (not isinstance(name, str) or not 1 <= len(name) <= 50 or not name.strip()
                or not isinstance(description, str) or len(description) > 100):
            raise ProductRejected(400)

    def create(self, *, owner_id: str, nickname: str, name: str, description: str,
               navigation_url: str, url_key: str, agreed: bool, now: int) -> int:
        self._text(name, description)
        if not navigation_url or not url_key or len(navigation_url) > 2048:
            raise ProductRejected(400)
        try:
            with self._connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                consent = conn.execute("SELECT 1 FROM policy_consent WHERE owner_id=?",
                                       (owner_id,)).fetchone()
                if not consent and not agreed:
                    raise ProductRejected(403)
                if not consent:
                    conn.execute("INSERT INTO policy_consent VALUES (?,?)", (owner_id, now))
                cursor = conn.execute(
                    """INSERT INTO works
                    (owner_id,name,description,navigation_url,url_key,nickname,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (owner_id, name, description, navigation_url, url_key,
                     nickname or "", now, now),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            raise ProductRejected(409) from None

    def update(self, *, owner_id: str, work_id: int, name: str, description: str,
               navigation_url: str, url_key: str, now: int) -> None:
        self._text(name, description)
        if not navigation_url or not url_key or len(navigation_url) > 2048:
            raise ProductRejected(400)
        try:
            with self._connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute("SELECT * FROM works WHERE id=?", (work_id,)).fetchone()
                if existing is None:
                    raise ProductRejected(404)
                if existing["owner_id"] != owner_id:
                    raise ProductRejected(403)
                changed = existing["url_key"] != url_key
                conn.execute("""UPDATE works SET name=?, description=?, navigation_url=?,
                    url_key=?, updated_at=?, revision=revision+?,
                    recommended=CASE WHEN ? THEN 0 ELSE recommended END WHERE id=?""",
                    (name, description, navigation_url, url_key, now,
                     int(changed), int(changed), work_id),
                )
        except sqlite3.IntegrityError:
            raise ProductRejected(409) from None

    def delete_owned(self, *, owner_id: str, work_id: int) -> None:
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute("SELECT owner_id FROM works WHERE id=?", (work_id,)).fetchone()
            if existing is None:
                raise ProductRejected(404)
            if existing["owner_id"] != owner_id:
                raise ProductRejected(403)
            conn.execute("DELETE FROM works WHERE id=?", (work_id,))

    def require_owner(self, *, owner_id: str, work_id: int) -> None:
        """타인 수정 입력에 대해 외부 URL 검증 호출 전에 기본 접근을 차단한다."""
        with self._connection() as conn:
            row = conn.execute("SELECT owner_id FROM works WHERE id=?", (work_id,)).fetchone()
        if row is None:
            raise ProductRejected(404)
        if row["owner_id"] != owner_id:
            raise ProductRejected(403)

    def is_visible(self, work_id: int) -> bool:
        with self._connection() as conn:
            row = conn.execute("SELECT visible FROM works WHERE id=?", (work_id,)).fetchone()
        return bool(row and row["visible"])

    def report(self, *, work_id: int, visitor_digest: str, reason: str, now: int) -> None:
        if reason not in REASONS:
            raise ProductRejected(400)
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            target = conn.execute("SELECT visible FROM works WHERE id=?", (work_id,)).fetchone()
            if target is None or not target["visible"]:
                raise ProductRejected(404)
            existing = conn.execute(
                "SELECT reported_at FROM report_dedupe WHERE work_id=? AND visitor_digest=?",
                (work_id, visitor_digest),
            ).fetchone()
            if existing and 0 <= now - existing["reported_at"] < REPORT_SECONDS:
                raise ProductRejected(409)
            if existing and now < existing["reported_at"]:
                raise ProductRejected(503)
            conn.execute("""INSERT INTO report_dedupe(work_id,visitor_digest,reported_at)
                VALUES (?,?,?) ON CONFLICT(work_id,visitor_digest)
                DO UPDATE SET reported_at=excluded.reported_at""",
                (work_id, visitor_digest, now),
            )
            conn.execute("INSERT INTO reports(work_id,reason,created_at) VALUES (?,?,?)",
                         (work_id, reason, now))
            # 중복 키는 24시간만 보관하고 신고 본문에는 방문자 식별자를 넣지 않는다.
            conn.execute("DELETE FROM report_dedupe WHERE reported_at<=?", (now - REPORT_SECONDS,))

    def purge_expired_dedupe(self, *, now: int) -> int:
        """외부 일별 작업에 연결할 식별자 만료 정리. 자동 예약은 별도 게이트."""
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            result = conn.execute("DELETE FROM report_dedupe WHERE reported_at<=?",
                                  (now - REPORT_SECONDS,))
            return result.rowcount

    def public_cards(self) -> list[dict]:
        with self._connection() as conn:
            rows = conn.execute("""SELECT id,name,description,navigation_url,nickname
                FROM works WHERE visible=1 ORDER BY id""").fetchall()
        # SP-08 Card의 이름/URL/소유자 표시 계약에만 해당. 외부 발행 미수행.
        return [dict(id=row["id"], name=row["name"], url=row["navigation_url"],
                     owner=row["nickname"], description=row["description"], origin="수강생")
                for row in rows]


class LocalProductViews:
    """실제 OAuth 기반 POST를 합성 SQLite에 연결하는 테스트용 URLConf 어댑터."""

    def __init__(self, *, oauth: DiscordDjangoOAuth, store: SyntheticStore,
                 verify_url: Callable[[str], object] | None = None,
                 clock: Callable[[], int | float] = time.time):
        self.oauth, self.store, self.verify_url, self.clock = oauth, store, verify_url, clock

    def urls(self):
        return [
            path("works/", self.oauth.protect_registration(self.create)),
            path("works/<int:work_id>/edit/", self.oauth.protect_registration(self.edit)),
            path("works/<int:work_id>/delete/", self.oauth.protect_identity(self.delete)),
            path("works/<int:work_id>/report/", ensure_csrf_cookie(csrf_protect(self.report))),
            path("public/sp05-catalog.json", self.catalog),
        ]

    def _now(self) -> int:
        value = self.clock()
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ProductRejected(503)
        return int(value)

    @staticmethod
    def _form_value(request, name: str, *, required: bool = False) -> str:
        values = request.POST.getlist(name)
        if len(values) > 1 or (required and len(values) != 1):
            raise ProductRejected(400)
        return values[0] if values else ""

    def _validated_url(self, request):
        if self.verify_url is None:
            raise ProductRejected(503)
        urls = request.POST.getlist("url")
        if len(urls) != 1 or not isinstance(urls[0], str):
            raise ProductRejected(400)
        try:
            candidate = self.verify_url(urls[0])
            if (not isinstance(candidate.navigation_url, str)
                    or not isinstance(candidate.identity_key, str)):
                raise ValueError
            return candidate
        except ProductRejected:
            raise
        except ValueError:
            raise ProductRejected(400) from None
        except Exception:
            raise ProductRejected(503) from None

    @staticmethod
    def _reply(function):
        try:
            return function()
        except ProductRejected as error:
            return HttpResponse(status=error.status)

    def create(self, request, *, verified_member):
        def operation():
            url = self._validated_url(request)
            consent = self._form_value(request, "agree_policy")
            work_id = self.store.create(
                owner_id=verified_member.discord_id, nickname=verified_member.nickname or "",
                name=self._form_value(request, "name", required=True),
                description=self._form_value(request, "description"),
                navigation_url=url.navigation_url, url_key=url.identity_key,
                agreed=consent == "yes", now=self._now(),
            )
            return JsonResponse({"id": work_id, "publication": "pending"}, status=202)
        return self._reply(operation)

    def edit(self, request, *, verified_member, work_id: int):
        def operation():
            self.store.require_owner(owner_id=verified_member.discord_id, work_id=work_id)
            url = self._validated_url(request)
            self.store.update(
                owner_id=verified_member.discord_id, work_id=work_id,
                name=self._form_value(request, "name", required=True),
                description=self._form_value(request, "description"),
                navigation_url=url.navigation_url, url_key=url.identity_key, now=self._now(),
            )
            return JsonResponse({"publication": "pending"}, status=202)
        return self._reply(operation)

    def delete(self, request, *, discord_id: str, work_id: int):
        def operation():
            self.store.delete_owned(owner_id=discord_id, work_id=work_id)
            return JsonResponse({"removal": "pending"}, status=202)
        return self._reply(operation)

    def _cookie_parts(self, value: str, now: int) -> tuple[str, str] | None:
        if not isinstance(value, str) or len(value) > 128:
            return None
        pieces = value.split(".")
        if (len(pieces) != 4 or pieces[0] != "v1" or not pieces[1].isascii()
                or not pieces[1].isdecimal() or len(pieces[1]) > 12
                or len(pieces[2]) != 24 or not pieces[2].isascii()
                or not all(c.isalnum() or c in "-_" for c in pieces[2])
                or re.fullmatch(r"[0-9a-f]{64}", pieces[3], flags=re.ASCII) is None):
            return None
        issued = int(pieces[1])
        if issued > now or now - issued >= VISITOR_SECONDS:
            return None
        signed = ".".join(pieces[:3])
        signature = hmac.new(settings.SECRET_KEY.encode("utf-8"),
                             ("sp05-cookie|" + signed).encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(pieces[3], signature):
            return None
        visitor_digest = hmac.new(settings.SECRET_KEY.encode("utf-8"),
                                  ("sp05-dedupe|" + pieces[2]).encode("ascii"), hashlib.sha256).hexdigest()
        return signed, visitor_digest

    def _new_cookie(self, now: int) -> str:
        import base64
        random_id = base64.urlsafe_b64encode(secrets.token_bytes(18)).decode("ascii")
        signed = f"v1.{now}.{random_id}"
        signature = hmac.new(settings.SECRET_KEY.encode("utf-8"),
                             ("sp05-cookie|" + signed).encode("ascii"), hashlib.sha256).hexdigest()
        return f"{signed}.{signature}"

    def report(self, request, work_id: int):
        def operation():
            self.oauth._boundary(request, unsafe=request.method == "POST")
            now = self._now()
            if request.method == "GET":
                if not self.store.is_visible(work_id):
                    raise ProductRejected(404)
                value = request.COOKIES.get(COOKIE_NAME)
                if self._cookie_parts(value, now) is None:
                    value = self._new_cookie(now)
                response = JsonResponse({"reasons": sorted(REASONS)})
                response.set_cookie(COOKIE_NAME, value, max_age=VISITOR_SECONDS, secure=True,
                                    httponly=True, samesite="Lax", path="/")
                return response
            if request.method != "POST":
                return HttpResponse(status=405)
            cookie = self._cookie_parts(request.COOKIES.get(COOKIE_NAME), now)
            if cookie is None:
                raise ProductRejected(403)
            reasons = request.POST.getlist("reason")
            if len(reasons) != 1:
                raise ProductRejected(400)
            self.store.report(work_id=work_id, visitor_digest=cookie[1],
                              reason=reasons[0], now=now)
            return JsonResponse({"moderation": "pending"}, status=202)
        try:
            return self._reply(operation)
        except _Denied as error:
            return HttpResponse(status=error.status)

    def catalog(self, request):
        try:
            self.oauth._boundary(request)
            if request.method != "GET":
                return HttpResponse(status=405)
            return JsonResponse({"works": self.store.public_cards()})
        except _Denied as error:
            return HttpResponse(status=error.status)
