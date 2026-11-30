"""SP-03 로컬 합성 스냅샷 발행과 단조 활성 버전 시험. 운영 배포용이 아니다."""

from __future__ import annotations

from hashlib import sha256
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
from threading import Lock
import time
from uuid import uuid4


FILE_LOCK_TIMEOUT_SECONDS = 2.0


@contextmanager
def local_publish_lock(root: Path):
    """동일 로컬 파일시스템의 복수 프로세스를 직렬화한다.

    크래시 뒤 남은 잠금 디렉터리를 자동 삭제하지 않고 공개 작업을 중단한다.
    서로 다른 호스트·Cloudflare 발행의 CAS/fencing 증거는 아니다.
    """
    path = root / ".publisher-lock"
    deadline = time.monotonic() + FILE_LOCK_TIMEOUT_SECONDS
    while True:
        try:
            path.mkdir()
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise RuntimeError("local_publisher_lock_unavailable") from None
            time.sleep(0.02)
    try:
        yield
    finally:
        path.rmdir()


class SyntheticPublisher:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = Lock()  # 이 프로토타입의 단일 프로세스 내부 경합만 보호

    def active(self) -> dict | None:
        try:
            manifest = json.loads((self.root / "active.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise RuntimeError("invalid_active_manifest") from exc
        if (not isinstance(manifest, dict) or type(manifest.get("version")) is not int
                or manifest["version"] < 1
                or not isinstance(manifest.get("snapshot_id"), str)
                or not re.fullmatch(r"v[1-9][0-9]*-[0-9a-f]{12}", manifest["snapshot_id"])
                or any(not isinstance(manifest.get(key), str)
                       or not re.fullmatch(r"[0-9a-f]{64}", manifest[key])
                       for key in ("html_sha256", "catalog_sha256"))):
            raise RuntimeError("invalid_active_manifest")
        return manifest

    def publish(self, version: int, entries: list[dict], *, fail_before_activate: bool = False) -> bool:
        if type(version) is not int or version < 1:
            raise ValueError("positive integer version required")
        with self.lock, local_publish_lock(self.root):
            previous = self.active()
            if previous and version <= previous["version"]:
                return False

            public = []
            for entry in entries:
                if not entry.get("visible", True):
                    continue
                url = entry["url"]
                # 실제 등록 URL 검사는 SP-06/07에서 별도로 완성한다.
                if not url.startswith("https://example.invalid/"):
                    raise ValueError("synthetic fixture destination only")
                public.append({"name": entry["name"], "url": url})

            catalog = json.dumps(public, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            links = "".join(
                '<li><a target="_blank" rel="noopener noreferrer" href="{}">{}</a></li>'.format(
                    escape(item["url"], quote=True), escape(item["name"]))
                for item in public
            )
            html = ('<!doctype html><html lang="ko"><meta charset="utf-8">'
                    '<title>합성 갤러리</title><main><ul>' + links + '</ul></main></html>').encode("utf-8")
            snapshot_id = f"v{version}-{uuid4().hex[:12]}"
            snapshot = self.root / "snapshots" / snapshot_id
            snapshot.mkdir(parents=True, exist_ok=False)
            temp = self.root / f"active-{uuid4().hex}.tmp"
            try:
                (snapshot / "index.html").write_bytes(html)
                (snapshot / "catalog.json").write_bytes(catalog)
                if fail_before_activate:
                    raise RuntimeError("injected_before_activation")

                manifest = {"version": version, "snapshot_id": snapshot_id,
                            "html_sha256": sha256(html).hexdigest(),
                            "catalog_sha256": sha256(catalog).hexdigest()}
                temp.write_text(json.dumps(manifest), encoding="utf-8")
                os.replace(temp, self.root / "active.json")
            except (OSError, ValueError, RuntimeError):
                temp.unlink(missing_ok=True)
                shutil.rmtree(snapshot)
                raise
            return self.active() == manifest

    def asset(self, path: str, *, manifest: dict | None = None) -> tuple[int, bytes, str]:
        if path not in {"/", "/index.html", "/catalog.json"}:
            return 404, b"", "text/plain"
        if manifest is None:
            try:
                manifest = self.active()
            except RuntimeError:
                return 503, b"maintenance", "text/plain"
        if manifest is None:
            return 503, b"maintenance", "text/plain"
        filename = "catalog.json" if path == "/catalog.json" else "index.html"
        expected = manifest["catalog_sha256"] if filename == "catalog.json" else manifest["html_sha256"]
        try:
            content = (self.root / "snapshots" / manifest["snapshot_id"] / filename).read_bytes()
        except (FileNotFoundError, OSError):
            return 503, b"maintenance", "text/plain"
        if sha256(content).hexdigest() != expected:
            return 503, b"maintenance", "text/plain"
        return 200, content, "application/json" if filename == "catalog.json" else "text/html"


def make_http_server(publisher: SyntheticPublisher) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            code, content, content_type = publisher.asset(self.path)
            self.send_response(code)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)
