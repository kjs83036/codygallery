"""SP-11: 외부 서비스 없이 SQLite로 검증하는 익명 클릭·7일 인기순 계약.

호출자는 SP-05의 7일 서명 방문 쿠키를 먼저 검증하고 HMAC digest만 전달한다.
공개 URL 안전성·현재 실제 DB/발행은 이 모형의 대상이 아니다.
"""

from __future__ import annotations

from contextlib import contextmanager
import math
from pathlib import Path
import re
import sqlite3


DAY = 86400
WEEK = 7 * DAY
YEAR = 365 * DAY  # 합성 기간 산정. 운영에서는 달력상 1년 기준 재검토.
PAGE_SIZE = 12
VISITOR_DIGEST = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)


class ClickRejected(Exception):
    """사용자 개인정보 및 DB 예외를 노출하지 않는 입력/상태 오류."""

    def __init__(self, status: int):
        self.status = status
        super().__init__("click_event_rejected")


def _valid_time(value: object) -> int:
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ClickRejected(400)
    return int(value)


class ClickStore:
    """일회용 SQLite 파일, 공개 작품과 방문자별 클릭 기준을 한 트랜잭션에 보존."""

    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        with self._db() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS works (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL,
                    owner TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    revision INTEGER NOT NULL CHECK(revision > 0),
                    visible INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS click_gate (
                    work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
                    visitor_digest TEXT NOT NULL,
                    last_valid_at INTEGER NOT NULL,
                    PRIMARY KEY (work_id, visitor_digest)
                );
                CREATE TABLE IF NOT EXISTS click_events (
                    id INTEGER PRIMARY KEY,
                    work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL,
                    occurred_at INTEGER NOT NULL,
                    visitor_digest TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS click_recent ON click_events(work_id,revision,occurred_at);
                CREATE TABLE IF NOT EXISTS daily_totals (
                    day_start INTEGER NOT NULL,
                    work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL,
                    valid_count INTEGER NOT NULL,
                    PRIMARY KEY(day_start,work_id,revision)
                );
            """)

    @contextmanager
    def _db(self):
        conn = sqlite3.connect(str(self.database_path), timeout=10)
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

    def add_work(self, *, work_id: int, name: str, description: str, url: str,
                 owner: str, created_at: int, revision: int = 1, visible: bool = True) -> None:
        if (type(work_id) is not int or work_id < 1 or type(revision) is not int or revision < 1
                or not isinstance(name, str) or not isinstance(description, str)
                or not isinstance(url, str) or not isinstance(owner, str)):
            raise ValueError("invalid fixture")
        with self._db() as conn:
            conn.execute("INSERT INTO works VALUES(?,?,?,?,?,?,?,?)",
                         (work_id, name, description, url, owner,
                          _valid_time(created_at), revision, int(visible)))

    def update_work(self, work_id: int, *, revision: int | None = None,
                    visible: bool | None = None) -> None:
        with self._db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT revision,visible FROM works WHERE id=?", (work_id,)).fetchone()
            if row is None:
                raise ClickRejected(404)
            target_revision = row["revision"] if revision is None else revision
            if type(target_revision) is not int or target_revision < row["revision"]:
                raise ClickRejected(409)
            conn.execute("UPDATE works SET revision=?,visible=? WHERE id=?",
                         (target_revision, row["visible"] if visible is None else int(visible), work_id))

    def accept(self, *, work_id: int, revision: int, visitor_digest: str,
               now: int | float, method: str = "POST", user_activation: bool = True,
               prefetch: bool = False) -> bool:
        """유효 클릭만 저장. 중복은 False, 비정상/미리보기 요청은 거부.

        `user_activation`은 클라이언트의 주장에 불과하며 봇 방어 증거는 아니다.
        실제 호출자는 SP-05의 만료되지 않은 방문 쿠키 서명 검증을 선행해야 한다.
        """
        timestamp = _valid_time(now)
        if (type(work_id) is not int or work_id < 1 or type(revision) is not int or revision < 1
                or not isinstance(visitor_digest, str)
                or VISITOR_DIGEST.fullmatch(visitor_digest) is None
                or method != "POST" or user_activation is not True or prefetch is True):
            raise ClickRejected(400)
        with self._db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            work = conn.execute("SELECT revision,visible FROM works WHERE id=?", (work_id,)).fetchone()
            if work is None or not work["visible"] or revision != work["revision"]:
                raise ClickRejected(404)
            previous = conn.execute("""SELECT last_valid_at FROM click_gate
                WHERE work_id=? AND visitor_digest=?""", (work_id, visitor_digest)).fetchone()
            if previous and timestamp < previous["last_valid_at"]:
                raise ClickRejected(503)
            if previous and timestamp - previous["last_valid_at"] < DAY:
                return False
            conn.execute("""INSERT INTO click_gate VALUES(?,?,?)
                ON CONFLICT(work_id,visitor_digest)
                DO UPDATE SET last_valid_at=excluded.last_valid_at""",
                (work_id, visitor_digest, timestamp))
            conn.execute("""INSERT INTO click_events(work_id,revision,occurred_at,visitor_digest)
                VALUES(?,?,?,?)""", (work_id, revision, timestamp, visitor_digest))
            return True

    def _ordered(self, *, now: int, sort: str, search: str) -> list[dict]:
        if sort not in {"popular", "latest"}:
            raise ClickRejected(400)
        if not isinstance(search, str) or len(search) > 100:
            raise ClickRejected(400)
        with self._db() as conn:
            rows = conn.execute("""SELECT w.id,w.name,w.description,w.url,w.owner,w.created_at,
                COALESCE(COUNT(e.id),0) AS score FROM works AS w
                LEFT JOIN click_events AS e ON e.work_id=w.id AND e.revision=w.revision
                AND e.occurred_at>? AND e.occurred_at<=?
                WHERE w.visible=1
                GROUP BY w.id""", (now - WEEK, now)).fetchall()
        needle = search.casefold()
        matches = [row for row in rows if needle in row["name"].casefold()
                   or needle in row["description"].casefold()]
        if sort == "popular":
            matches.sort(key=lambda row: (-row["score"], -row["created_at"], row["id"]))
        else:
            matches.sort(key=lambda row: (-row["created_at"], row["id"]))
        # 실제 발행기는 이 허용 필드만 사용한다. 점수·revision·visitor_digest는 비공개.
        return [dict(id=row["id"], name=row["name"], description=row["description"],
                     url=row["url"], owner=row["owner"], origin="수강생") for row in matches]

    def catalog(self, *, now: int | float, sort: str = "popular", search: str = "") -> list[dict]:
        return self._ordered(now=_valid_time(now), sort=sort, search=search)

    def snapshot(self, *, now: int | float) -> dict:
        """클릭 수는 내보내지 않고 공개 카드와 정렬된 ID 두 배열만 제공한다."""
        latest = self.catalog(now=now, sort="latest")
        popular = self.catalog(now=now, sort="popular")
        return {"works": latest, "popular_ids": [row["id"] for row in popular],
                "latest_ids": [row["id"] for row in latest]}

    def page(self, *, now: int | float, sort: str = "popular", search: str = "",
             offset: int = 0) -> dict:
        if type(offset) is not int or offset < 0:
            raise ClickRejected(400)
        ordered = self.catalog(now=now, sort=sort, search=search)
        items = ordered[offset:offset + PAGE_SIZE]
        next_offset = offset + PAGE_SIZE if offset + PAGE_SIZE < len(ordered) else None
        return {"items": items, "next_offset": next_offset}

    def rollup_day(self, *, day_start: int, now: int) -> int:
        """완료된 UTC 일자만 비식별 집계. 동일 날짜 반복 실행에도 합계가 늘지 않는다."""
        timestamp = _valid_time(now)
        if (type(day_start) is not int or day_start < 0 or day_start % DAY
                or day_start + DAY > timestamp or day_start + YEAR <= timestamp):
            raise ClickRejected(400)
        with self._db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            # 이미 닫은 날짜는 재계산 대상. 분 단위 과거 이벤트가 미보존일 경우
            # 재집계 근거를 잃으므로 7일 이상 오래된 날짜는 건드리지 않는다.
            if day_start < timestamp - WEEK:
                raise ClickRejected(409)
            counts = conn.execute("""SELECT work_id,revision,COUNT(*) AS total
                FROM click_events WHERE occurred_at>=? AND occurred_at<?
                GROUP BY work_id,revision""", (day_start, day_start + DAY)).fetchall()
            conn.execute("DELETE FROM daily_totals WHERE day_start=?", (day_start,))
            conn.executemany("""INSERT INTO daily_totals
                (day_start,work_id,revision,valid_count) VALUES (?,?,?,?)""",
                [(day_start, row["work_id"], row["revision"], row["total"]) for row in counts])
            return sum(row["total"] for row in counts)

    def purge_expired(self, *, now: int | float) -> dict:
        """사전 집계가 완료된 뒤에만 호출할 수 있는 개별키·원시 클릭 만료 절차."""
        timestamp = _valid_time(now)
        with self._db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            # 원시 데이터 소거 전, 해당 날짜의 일별 집계가 존재한다는 증거가 필요하다.
            dates = conn.execute("""SELECT DISTINCT (occurred_at / ?) * ? AS day
                FROM click_events WHERE occurred_at<=?""",
                (DAY, DAY, timestamp - WEEK)).fetchall()
            for entry in dates:
                count = conn.execute("SELECT COUNT(*) FROM daily_totals WHERE day_start=?",
                                     (entry["day"],)).fetchone()[0]
                if count == 0:
                    raise ClickRejected(503)
            clicks = conn.execute("DELETE FROM click_events WHERE occurred_at<=?",
                                  (timestamp - WEEK,)).rowcount
            gate = conn.execute("DELETE FROM click_gate WHERE last_valid_at<=?",
                                (timestamp - DAY,)).rowcount
            daily = conn.execute("DELETE FROM daily_totals WHERE day_start+?<=?",
                                 (YEAR, timestamp)).rowcount
            return {"clicks": clicks, "dedupe_keys": gate, "daily": daily}
