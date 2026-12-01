"""소유 루프백 fixture에서만 Playwright 하위 요청·종료·크기 한도를 검증한다."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


MAX_CAPTURE_SECONDS = 20  # 후보값. 실제 OS CPU/RSS/네트워크 강제 제한은 별도 게이트다.
MAX_SCREENSHOT_BYTES = 1024 * 1024


class OwnedHandler(BaseHTTPRequestHandler):
    canary_url = ""

    def send(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self) -> None:
        if self.path == "/":
            body = f'''<!doctype html><html lang="ko"><body>
<h1>소유 합성 캡처</h1>
<img id="owned-image" src="/image.svg" alt="소유 이미지">
<iframe src="/frame" title="합성 iframe"></iframe>
<img src="{self.canary_url}/blocked-image" alt="차단 확인">
<script src="/script.js"></script></body></html>'''
            self.send(200, "text/html; charset=utf-8", body.encode("utf-8"))
        elif self.path == "/image.svg":
            self.send(200, "image/svg+xml", b'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="140"><rect width="300" height="140" fill="navy"/></svg>')
        elif self.path == "/frame":
            self.send(200, "text/html; charset=utf-8", (
                f'<body>소유 iframe<img src="{self.canary_url}/blocked-frame" alt="차단 확인"></body>'
            ).encode("utf-8"))
        elif self.path == "/script.js":
            self.send(200, "text/javascript", (
                f'fetch("{self.canary_url}/blocked-fetch").catch(() => null)'
                '.finally(() => document.body.dataset.fetchFinished = "yes");'
            ).encode("utf-8"))
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", self.canary_url + "/blocked-redirect")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/slow":
            time.sleep(1)
            self.send(200, "text/plain", b"late")
        elif self.path == "/large":
            body = '''<!doctype html><canvas width="1280" height="720" id="pixels"></canvas>
<script>const c=document.getElementById('pixels'),x=c.getContext('2d');
const p=x.createImageData(1280,720);let s=123456789;
for(let i=0;i<p.data.length;i+=4){s=(Math.imul(s,1664525)+1013904223)>>>0;
p.data[i]=s&255;p.data[i+1]=(s>>>8)&255;p.data[i+2]=(s>>>16)&255;p.data[i+3]=255;}
x.putImageData(p,0,0);document.body.dataset.ready='yes';</script>'''
            self.send(200, "text/html; charset=utf-8", body.encode("utf-8"))
        else:
            self.send(404, "text/plain", b"not found")

    def log_message(self, _format, *args) -> None:
        pass


class CanaryHandler(BaseHTTPRequestHandler):
    counter = 0
    lock = threading.Lock()

    def do_GET(self) -> None:
        with self.lock:
            self.__class__.counter += 1
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, _format, *args) -> None:
        pass


def start_server(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def run() -> dict:
    checks = []
    fixture, fixture_thread = start_server(OwnedHandler)
    canary, canary_thread = start_server(CanaryHandler)
    base = f"http://127.0.0.1:{fixture.server_port}"
    canary_base = f"http://127.0.0.1:{canary.server_port}"
    OwnedHandler.canary_url = canary_base
    CanaryHandler.counter = 0
    allowed, blocked = [], []

    def record(name: str, passed: bool, detail=None) -> None:
        checks.append({"case": name, "pass": bool(passed), "detail": detail})
        if not passed:
            raise AssertionError(f"{name}: {detail!r}")

    try:
        # 소유 canary 양성 대조; 브라우저 거부 후 이 수가 증가해서는 안 된다.
        from urllib.request import ProxyHandler, build_opener
        with build_opener(ProxyHandler({})).open(canary_base + "/positive", timeout=2) as response:
            record("canary_positive_control", response.status == 200 and response.read() == b"ok")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True,
                                                 args=["--disable-background-networking"])
            try:
                context = browser.new_context(viewport={"width": 640, "height": 360},
                                              service_workers="block")

                def route_owned(route):
                    request = route.request
                    row = {"resource": request.resource_type,
                           "path": request.url.split("/", 3)[-1]}
                    if request.url.startswith(base + "/"):
                        allowed.append(row)
                        # 계속 진행/302 응답은 다음 hop의 라우팅 검사를 우회할 수 있다.
                        # 이 실험에서는 모든 redirect를 응답 경계에서 실패 처리한다.
                        response = route.fetch(max_redirects=0, timeout=5000)
                        if response.status in {301, 302, 303, 307, 308}:
                            blocked.append({"resource": "redirect", "path": "blocked-redirect"})
                            route.fulfill(status=403, body="redirect blocked",
                                          headers={"Content-Type": "text/plain"})
                        else:
                            route.fulfill(response=response)
                    else:
                        blocked.append(row)
                        route.abort()

                context.route("**/*", route_owned)
                page = context.new_page()
                started = time.monotonic()
                page.goto(base + "/", wait_until="load", timeout=5000)
                page.wait_for_function("document.body.dataset.fetchFinished === 'yes'", timeout=3000)
                record("document_script_image_iframe_observed", all(
                    any(item["path"] == path for item in allowed)
                    for path in ("", "script.js", "image.svg", "frame")),
                    sorted(set(item["path"] for item in allowed)))
                record("subresource_canary_blocked", all(
                    any(item["path"] == target for item in blocked)
                    for target in ("blocked-image", "blocked-frame", "blocked-fetch")),
                    sorted(set(item["path"] for item in blocked)))

                capture = page.screenshot(type="png", animations="disabled", timeout=5000)
                record("owned_screenshot_within_one_mib", len(capture) <= MAX_SCREENSHOT_BYTES,
                       len(capture))
                screenshot_sha = hashlib.sha256(capture).hexdigest()
                redirect_response = page.goto(base + "/redirect", wait_until="load", timeout=3000)
                redirect_blocked = redirect_response is not None and redirect_response.status == 403
                record("redirect_to_owned_canary_blocked", redirect_blocked and any(
                    item["path"] == "blocked-redirect" for item in blocked),
                    {"redirect_failed": redirect_blocked, "blocked": blocked, "page_url": page.url})

                try:
                    page.goto(base + "/slow", wait_until="load", timeout=150)
                except PlaywrightTimeoutError:
                    slow_blocked = True
                else:
                    slow_blocked = False
                record("slow_document_timeout", slow_blocked)

                page.set_viewport_size({"width": 1280, "height": 720})
                page.goto(base + "/large", wait_until="load", timeout=5000)
                page.wait_for_function("document.body.dataset.ready === 'yes'", timeout=3000)
                oversized = page.screenshot(type="png", timeout=5000)
                record("oversized_png_rejected_by_candidate_limit",
                       len(oversized) > MAX_SCREENSHOT_BYTES, len(oversized))
                elapsed_ms = (time.monotonic() - started) * 1000
                record("capture_under_twenty_second_candidate", elapsed_ms < MAX_CAPTURE_SECONDS * 1000,
                       round(elapsed_ms, 3))
                context.close()
            finally:
                browser.close()
        record("blocked_canary_received_no_browser_get", CanaryHandler.counter == 1,
               CanaryHandler.counter)
        return {"status": "PASS", "checks": checks,
                "passed": sum(row["pass"] for row in checks), "total": len(checks),
                "screenshot_bytes": len(capture), "screenshot_sha256": screenshot_sha,
                "oversized_png_bytes": len(oversized), "allowed_requests": allowed,
                "blocked_requests": blocked, "canary_total_get": CanaryHandler.counter,
                "browser_flow_elapsed_ms": round(elapsed_ms, 3),
                "max_seconds_candidate": MAX_CAPTURE_SECONDS,
                "max_image_bytes_candidate": MAX_SCREENSHOT_BYTES,
                "scope": "owned 127.0.0.1 HTTP fixtures, Playwright route abort only; no OS egress enforcement"}
    finally:
        for server, thread in ((fixture, fixture_thread), (canary, canary_thread)):
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("기존 결과를 덮어쓰지 않는다")
    report = run()
    report["run_at_utc"] = datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"capture checks={report['passed']}/{report['total']} output={args.output}")


if __name__ == "__main__":
    main()
