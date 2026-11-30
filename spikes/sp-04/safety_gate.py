"""SP-04 로컬 합성 긴급 안전 상태 게이트. 운영 CDN 차단을 대체하지 않는다."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4


class SafetyLedger:
    def __init__(self, root: Path):
        self.path = root / "safety.json"
        self.lock = Lock()
        self.minimum_generation = 0
        self.force_maintenance = False

    def initialize(self) -> None:
        if self.path.exists():
            raise ValueError("existing safety state requires explicit verification")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write({"generation": 0, "blocked_urls": []})

    def _atomic_write(self, payload: dict) -> None:
        tmp = self.path.with_name("safety-" + uuid4().hex + ".tmp")
        try:
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)

    def read(self) -> dict | None:
        if self.force_maintenance:
            return None
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
            if (not isinstance(state, dict) or type(state.get("generation")) is not int
                    or state["generation"] < self.minimum_generation
                    or not isinstance(state.get("blocked_urls"), list)
                    or any(not isinstance(x, str) for x in state["blocked_urls"])):
                return None
            return state
        except (FileNotFoundError, OSError, ValueError, KeyError, TypeError):
            return None

    def block(self, url: str) -> bool:
        if not url.startswith("https://example.invalid/"):
            raise ValueError("synthetic fixture URL required")
        with self.lock:
            previous = self.read()
            if previous is None:
                self.force_maintenance = True
                raise RuntimeError("safety_state_unavailable")
            if url in previous["blocked_urls"]:
                return False
            next_state = {"generation": previous["generation"] + 1,
                          "blocked_urls": sorted([*previous["blocked_urls"], url])}
            try:
                self._atomic_write(next_state)
                self.minimum_generation = next_state["generation"]
                if self.read() != next_state:
                    raise RuntimeError("safety_write_not_verified")
            except (OSError, ValueError, RuntimeError):
                # 단일 합성 프로세스 내에서 안전 기록 실패 뒤 공개를 즉시 막는다.
                self.force_maintenance = True
                raise
            return True


class SafeGallery:
    def __init__(self, publisher, ledger: SafetyLedger):
        self.publisher = publisher
        self.ledger = ledger

    def asset(self, path: str) -> tuple[int, bytes, str]:
        if path not in {"/", "/index.html", "/catalog.json"}:
            return 404, b"", "text/plain"
        state = self.ledger.read()
        if state is None:
            return 503, b"maintenance", "text/plain"
        try:
            manifest = self.publisher.active()
        except RuntimeError:
            return 503, b"maintenance", "text/plain"
        if manifest is None:
            return 503, b"maintenance", "text/plain"
        status, body, content_type = self.publisher.asset("/catalog.json", manifest=manifest)
        if status != 200:
            return 503, b"maintenance", "text/plain"
        try:
            entries = json.loads(body)
            if any(item["url"] in state["blocked_urls"] for item in entries):
                return 503, b"maintenance", "text/plain"
        except (ValueError, TypeError, KeyError):
            return 503, b"maintenance", "text/plain"
        # 카탈로그 검사와 실제 반환은 같은 불변 스냅샷을 읽는다.
        return self.publisher.asset(path, manifest=manifest)


def make_http_server(gallery: SafeGallery) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            status, body, content_type = gallery.asset(self.path)
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)
