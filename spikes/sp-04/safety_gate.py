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
        # 공개본 디렉터리만 과거 백업으로 복구하더라도 별도 안전 세대는 남긴다.
        # 전체 디스크/상위 디렉터리 롤백 보호는 별도의 신뢰 저장소(SP-09)가 필요하다.
        self.anchor_path = root.parent / ("." + root.name + "-safety-anchor")
        self.pending_path = root.parent / ("." + root.name + "-safety-pending")
        self.lock = Lock()
        self.minimum_generation = 0
        self.force_maintenance = False

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 기존 공개본/상태가 있는 폴더에서 누락된 차단 기록을 빈 목록으로 재생성하면 안 된다.
        if (any(self.path.parent.iterdir()) or self.anchor_path.exists()
                or self.pending_path.exists()):
            raise ValueError("existing state requires verified restore")
        self._write_anchor(0)
        self._atomic_write({"generation": 0, "blocked_urls": []})

    def _write_anchor(self, generation: int) -> None:
        tmp = self.anchor_path.with_name(self.anchor_path.name + "-" + uuid4().hex + ".tmp")
        try:
            tmp.write_text(str(generation), encoding="ascii")
            os.replace(tmp, self.anchor_path)
        finally:
            tmp.unlink(missing_ok=True)

    def _atomic_write(self, payload: dict) -> None:
        tmp = self.path.with_name("safety-" + uuid4().hex + ".tmp")
        try:
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)

    def read(self) -> dict | None:
        if self.force_maintenance or self.pending_path.exists():
            return None
        try:
            saved_generation = int(self.anchor_path.read_text(encoding="ascii"))
            if saved_generation < 0:
                return None
            state = json.loads(self.path.read_text(encoding="utf-8"))
            if (not isinstance(state, dict) or type(state.get("generation")) is not int
                    or state["generation"] < max(self.minimum_generation, saved_generation)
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
                # 중간 충돌·쓰기 실패 시 다른 프로세스에서도 점검 상태를 유지한다.
                self.pending_path.write_text("pending", encoding="utf-8")
                self._atomic_write(next_state)
                self.minimum_generation = next_state["generation"]
                if json.loads(self.path.read_text(encoding="utf-8")) != next_state:
                    raise RuntimeError("safety_write_not_verified")
                self._write_anchor(next_state["generation"])
                self.pending_path.unlink()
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
            # 단일 프로세스 안에서 차단 완료보다 늦게 과거 응답을 쓰지 않도록 한다.
            with gallery.ledger.lock:
                status, body, content_type = gallery.asset(self.path)
                self.send_response(status)
                self.send_header("Content-Type", content_type + "; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Robots-Tag", "noindex, nofollow")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)
