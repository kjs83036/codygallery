"""SP-10 합성 운영 감지·알림 중복 제한 게이트."""

from __future__ import annotations

from hashlib import sha256
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


PROJECT_HOST = re.compile(
    r"(?:[0-9a-f]{8}\.)?codygallery-sp10-[a-z0-9-]{6,32}\.pages\.dev\Z"
)
EVENT_TYPES = frozenset({
    "publish_failed", "report_created", "free_limit_near", "backend_down",
    "backend_recovered",
})


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_monitor_url(url: str) -> None:
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname
            or not PROJECT_HOST.fullmatch(parts.hostname)
            or parts.username is not None or parts.password is not None
            or parts.port not in (None, 443)
            or parts.query or parts.fragment
            or not parts.path.startswith("/") or len(parts.path) > 128):
        raise ValueError("monitor_url_out_of_scope")


def classify_response(status: int, body: bytes, expected_sha256: str) -> dict:
    digest = sha256(body).hexdigest()
    healthy = status == 200 and digest == expected_sha256
    reason = "ok" if healthy else ("http_status" if status != 200 else "body_mismatch")
    return {"healthy": healthy, "status": status, "sha256": digest, "reason": reason}


def probe_external(url: str, expected_sha256: str, timeout: float = 10.0) -> dict:
    validate_monitor_url(url)
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected_digest_invalid")
    request = Request(url, headers={"User-Agent": "codygallery-sp10-monitor/1"})
    opener = build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            result = classify_response(response.status, response.read(), expected_sha256)
    except HTTPError as exc:
        result = classify_response(exc.code, exc.read(), expected_sha256)
    except URLError as exc:
        result = {
            "healthy": False, "status": 0, "sha256": "",
            "reason": type(exc.reason).__name__,
        }
    return {"url": url, **result}


class AlertLedger:
    """단일 프로세스 합성 원장. 운영 영구 저장소의 대체물이 아니다."""

    def __init__(self, dedup_seconds: int = 3600, retry_seconds: int = 60):
        if dedup_seconds < 1 or retry_seconds < 1:
            raise ValueError("alert_interval_invalid")
        self.dedup_seconds = dedup_seconds
        self.retry_seconds = retry_seconds
        self.events: dict[str, dict] = {}

    @staticmethod
    def _event_id(kind: str, key: str) -> str:
        if kind not in EVENT_TYPES or not isinstance(key, str) or not key or len(key) > 100:
            raise ValueError("alert_event_invalid")
        return sha256(f"sp10-alert-v1\0{kind}\0{key}".encode()).hexdigest()

    def observe(self, kind: str, key: str, now: int) -> dict:
        if type(now) is not int or now < 0:
            raise ValueError("alert_time_invalid")
        event_id = self._event_id(kind, key)
        state = self.events.get(event_id)
        if state is None or state["resolved"]:
            state = {
                "kind": kind, "key": key, "first_seen": now, "last_seen": now,
                "last_delivered": None, "next_retry": now, "resolved": False,
            }
            self.events[event_id] = state
            return {"event_id": event_id, "notify": True, "reason": "new"}
        state["last_seen"] = now
        if state["last_delivered"] is not None:
            if now - state["last_delivered"] < self.dedup_seconds:
                return {"event_id": event_id, "notify": False, "reason": "deduplicated"}
            return {"event_id": event_id, "notify": True, "reason": "dedup_window_elapsed"}
        if now < state["next_retry"]:
            return {"event_id": event_id, "notify": False, "reason": "retry_backoff"}
        return {"event_id": event_id, "notify": True, "reason": "retry_due"}

    def delivery(self, event_id: str, success: bool, now: int) -> None:
        if event_id not in self.events or type(success) is not bool or type(now) is not int:
            raise ValueError("alert_delivery_invalid")
        state = self.events[event_id]
        if success:
            state["last_delivered"] = now
            state["next_retry"] = now
        else:
            state["last_delivered"] = None
            state["next_retry"] = now + self.retry_seconds

    def resolve(self, kind: str, key: str, now: int) -> None:
        event_id = self._event_id(kind, key)
        if event_id not in self.events or type(now) is not int:
            raise ValueError("alert_resolution_invalid")
        self.events[event_id]["resolved"] = True
        self.events[event_id]["last_seen"] = now
