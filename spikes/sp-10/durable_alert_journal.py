"""SP-10 합성 알림의 SQLite 영구 기록·다중 실행기 선점 실험."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import math
import re
import sqlite3
from uuid import uuid4

from ops_monitor import AlertLedger


class DurableAlertJournal:
    """원자적 선점과 재시도 이력을 저장한다. 외부 발송과의 정확히 한 번 전달은 보장하지 않는다."""

    def __init__(
        self, path: Path, dedup_seconds: int = 3600,
        retry_seconds: int = 60, lease_seconds: int = 30,
    ) -> None:
        if any(type(value) is not int or value < 1 for value in (
            dedup_seconds, retry_seconds, lease_seconds,
        )):
            raise ValueError("alert_interval_invalid")
        self.path = Path(path)
        if str(self.path) == ":memory:":
            raise ValueError("alert_durable_path_required")
        self.dedup_seconds = dedup_seconds
        self.retry_seconds = retry_seconds
        self.lease_seconds = lease_seconds
        with self._transaction() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS alert_events (
                    event_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    event_key TEXT NOT NULL,
                    incident INTEGER NOT NULL,
                    first_seen INTEGER NOT NULL,
                    last_seen INTEGER NOT NULL,
                    last_delivered INTEGER,
                    next_due INTEGER NOT NULL,
                    retry_pending INTEGER NOT NULL,
                    resolved INTEGER NOT NULL,
                    claim_id TEXT,
                    claimed_at INTEGER,
                    claim_until INTEGER
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS alert_journal (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL REFERENCES alert_events(event_id),
                    incident INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    at INTEGER NOT NULL
                )
            """)

    @contextmanager
    def _transaction(self):
        connection = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA synchronous = FULL")
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _time(now: int, error: str) -> None:
        if type(now) is not int or now < 0:
            raise ValueError(error)

    @staticmethod
    def _append(connection, event_id: str, incident: int, action: str, now: int) -> None:
        connection.execute(
            "INSERT INTO alert_journal (event_id, incident, action, at) VALUES (?, ?, ?, ?)",
            (event_id, incident, action, now),
        )

    def observe(self, kind: str, key: str, now: int) -> dict:
        self._time(now, "alert_time_invalid")
        event_id = AlertLedger._event_id(kind, key)
        with self._transaction() as connection:
            state = connection.execute(
                "SELECT * FROM alert_events WHERE event_id = ?", (event_id,),
            ).fetchone()
            opened = state is None
            reopened = state is not None and bool(state["resolved"])
            if state is not None and now < state["last_seen"]:
                raise ValueError("alert_time_regressed")
            if opened:
                incident = 1
                connection.execute("""
                    INSERT INTO alert_events
                        (event_id, kind, event_key, incident, first_seen, last_seen,
                         last_delivered, next_due, retry_pending, resolved)
                    VALUES (?, ?, ?, ?, ?, ?, NULL, ?, 0, 0)
                """, (event_id, kind, key, incident, now, now, now))
            elif reopened:
                incident = state["incident"] + 1
                connection.execute("""
                    UPDATE alert_events SET incident = ?, first_seen = ?, last_seen = ?,
                        last_delivered = NULL, next_due = ?, retry_pending = 0,
                        resolved = 0, claim_id = NULL, claimed_at = NULL, claim_until = NULL
                    WHERE event_id = ?
                """, (incident, now, now, now, event_id))
                self._append(connection, event_id, incident, "reopened", now)
            else:
                incident = state["incident"]
                connection.execute(
                    "UPDATE alert_events SET last_seen = ? WHERE event_id = ?",
                    (now, event_id),
                )
            self._append(connection, event_id, incident, "observed", now)

            if not opened and not reopened:
                if state["claim_id"] is not None and now < state["claim_until"]:
                    return {"event_id": event_id, "notify": False, "reason": "inflight", "claim_id": None}
                if now < state["next_due"]:
                    reason = "retry_backoff" if state["retry_pending"] else "deduplicated"
                    return {"event_id": event_id, "notify": False, "reason": reason, "claim_id": None}

            claim_id = uuid4().hex
            connection.execute("""
                UPDATE alert_events SET claim_id = ?, claimed_at = ?, claim_until = ?
                WHERE event_id = ?
            """, (claim_id, now, now + self.lease_seconds, event_id))
            self._append(connection, event_id, incident, "claimed", now)
            if opened:
                reason = "new"
            elif reopened:
                reason = "reopened"
            elif state["claim_id"] is not None:
                reason = "lease_expired"
            elif state["retry_pending"]:
                reason = "retry_due"
            else:
                reason = "dedup_window_elapsed"
            return {"event_id": event_id, "notify": True, "reason": reason, "claim_id": claim_id}

    def delivery(
        self, event_id: str, claim_id: str, success: bool, now: int,
        *, retry_after_seconds: float | None = None,
    ) -> None:
        self._time(now, "alert_delivery_invalid")
        if (type(event_id) is not str or not re.fullmatch(r"[0-9a-f]{64}", event_id)
                or type(claim_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", claim_id)
                or type(success) is not bool):
            raise ValueError("alert_delivery_invalid")
        if retry_after_seconds is not None and (
            success or type(retry_after_seconds) not in (int, float)
            or not math.isfinite(retry_after_seconds)
            or not 0 <= retry_after_seconds <= 3600
        ):
            raise ValueError("alert_delivery_invalid")
        retry_delay = max(
            self.retry_seconds, math.ceil(retry_after_seconds or 0),
        )
        with self._transaction() as connection:
            state = connection.execute(
                "SELECT * FROM alert_events WHERE event_id = ?", (event_id,),
            ).fetchone()
            if (state is None or state["resolved"] or state["claim_id"] != claim_id):
                raise ValueError("alert_claim_stale")
            if now < state["claimed_at"]:
                raise ValueError("alert_time_regressed")
            if now >= state["claim_until"]:
                raise ValueError("alert_claim_stale")
            connection.execute("""
                UPDATE alert_events SET last_delivered = ?, next_due = ?,
                    retry_pending = ?, claim_id = NULL, claimed_at = NULL, claim_until = NULL
                WHERE event_id = ?
            """, (
                now if success else state["last_delivered"],
                now + (self.dedup_seconds if success else retry_delay),
                0 if success else 1,
                event_id,
            ))
            self._append(
                connection, event_id, state["incident"],
                "delivery_succeeded" if success else "delivery_failed", now,
            )

    def resolve(self, kind: str, key: str, now: int) -> None:
        self._time(now, "alert_resolution_invalid")
        event_id = AlertLedger._event_id(kind, key)
        with self._transaction() as connection:
            state = connection.execute(
                "SELECT incident, last_seen, resolved FROM alert_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            if state is None:
                raise ValueError("alert_resolution_invalid")
            if now < state["last_seen"]:
                raise ValueError("alert_time_regressed")
            if not state["resolved"]:
                connection.execute("""
                    UPDATE alert_events SET resolved = 1, last_seen = ?,
                        claim_id = NULL, claimed_at = NULL, claim_until = NULL
                    WHERE event_id = ?
                """, (now, event_id))
                self._append(connection, event_id, state["incident"], "resolved", now)

    def history(self, event_id: str | None = None) -> list[dict]:
        if event_id is not None and (
            type(event_id) is not str or not re.fullmatch(r"[0-9a-f]{64}", event_id)
        ):
            raise ValueError("alert_event_invalid")
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            if event_id is None:
                rows = connection.execute("SELECT * FROM alert_journal ORDER BY sequence")
            else:
                rows = connection.execute(
                    "SELECT * FROM alert_journal WHERE event_id = ? ORDER BY sequence",
                    (event_id,),
                )
            return [dict(row) for row in rows]
        finally:
            connection.close()
