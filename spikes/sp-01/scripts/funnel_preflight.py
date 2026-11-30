"""Tailscale Funnel 준비용 합성 Django API의 루프백 접근 제어 시험.

기본 smoke는 외부 네트워크를 열지 않는다. serve는 로그인 이후 제한된
실험에서만 사용하며, 일회용 토큰을 환경변수로 전달해야 한다.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sys
from threading import Thread
import time
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIRequestHandler, make_server


ROOT = Path(__file__).resolve().parents[1]
ALLOW_PATHS = {"/healthz/": b'"ok"', "/probe/": b"Django probe"}
TOKEN_HEADER = "X-Spike-Probe-Token"


class SilentWSGIHandler(WSGIRequestHandler):
    def log_message(self, fmt, *args):
        pass


class ProbeHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_result(self, status: int, body: bytes = b"", *, marker: str = ""):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("Content-Length", str(len(body)))
        if marker:
            self.send_header("X-Spike", marker)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host", "").lower() not in self.server.allowed_hosts:
            self.send_result(421)
            return
        token = self.headers.get(TOKEN_HEADER, "")
        if not secrets.compare_digest(token, self.server.probe_token):
            self.send_result(403)
            return
        marker = ALLOW_PATHS.get(self.path)
        if marker is None:
            self.send_result(404)
            return
        try:
            target = Request(f"http://127.0.0.1:{self.server.upstream_port}{self.path}",
                             headers={"Host": f"127.0.0.1:{self.server.upstream_port}"})
            with urlopen(target, timeout=5) as response:
                body = response.read(32769)
                if (response.status != 200 or len(body) > 32768 or marker not in body
                        or response.headers.get("X-Spike") != "codygallery-sp01"):
                    self.send_result(502)
                    return
                self.send_result(200, body, marker="codygallery-sp01")
        except (OSError, ValueError):
            self.send_result(502)

    def do_POST(self):
        self.send_result(405)

    do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = do_POST


def validate_public_host(host: str | None) -> str | None:
    if host is None:
        return None
    if len(host) > 200 or not re.fullmatch(
        r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
        r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.ts\.net", host
    ):
        raise ValueError("valid two-label Tailscale hostname required")
    return host


@contextmanager
def probe_servers(token: str, port: int = 0, public_host: str | None = None):
    if len(token) < 32:
        raise ValueError("short probe token")
    if (os.environ.get("DATABASE_URL") or os.environ.get("SP01_ENV")
            or os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings") != "config.settings"):
        raise ValueError("non-synthetic Django environment is not allowed")
    public_host = validate_public_host(public_host)
    sys.path.insert(0, str(ROOT / "app"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.wsgi import get_wsgi_application

    upstream = make_server("127.0.0.1", 0, get_wsgi_application(),
                           handler_class=SilentWSGIHandler)
    with upstream, ThreadingHTTPServer(("127.0.0.1", port), ProbeHandler) as proxy:
        proxy.upstream_port = upstream.server_port
        proxy.probe_token = token
        proxy.allowed_hosts = {f"127.0.0.1:{proxy.server_port}",
                               f"localhost:{proxy.server_port}"}
        if public_host:
            proxy.allowed_hosts.update((public_host, f"{public_host}:443"))
        backend_thread = Thread(target=upstream.serve_forever, daemon=True)
        proxy_thread = Thread(target=proxy.serve_forever, daemon=True)
        backend_thread.start()
        proxy_thread.start()
        try:
            yield proxy.server_port
        finally:
            proxy.shutdown()
            upstream.shutdown()
            proxy_thread.join(timeout=6)
            backend_thread.join(timeout=6)


def probe_http(port: int, method: str, path: str, headers: dict[str, str]):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        return response.status, response.read(), dict(response.getheaders())
    finally:
        connection.close()


def smoke(output: Path) -> dict:
    if output.exists():
        raise ValueError("output already exists")
    token = secrets.token_urlsafe(40)
    checks = [
        ("anonymous", "GET", "/healthz/", {}, 403),
        ("wrong_token", "GET", "/healthz/", {TOKEN_HEADER: "invalid"}, 403),
        ("health", "GET", "/healthz/", {TOKEN_HEADER: token}, 200),
        ("probe", "GET", "/probe/", {TOKEN_HEADER: token}, 200),
        ("unknown", "GET", "/admin/", {TOKEN_HEADER: token}, 404),
        ("query_string", "GET", "/healthz/?x=1", {TOKEN_HEADER: token}, 404),
        ("method", "POST", "/healthz/", {TOKEN_HEADER: token}, 405),
        ("unexpected_host", "GET", "/healthz/",
         {TOKEN_HEADER: token, "Host": "foreign.invalid"}, 421),
        ("spoofed_forwarded_host", "GET", "/healthz/",
         {TOKEN_HEADER: token, "X-Forwarded-Host": "foreign.invalid",
          "X-Forwarded-Proto": "http"}, 200),
    ]
    results = []
    started = datetime.now(timezone.utc).isoformat()
    with probe_servers(token) as port:
        for name, method, path, headers, expected in checks:
            received, body, response_headers = probe_http(port, method, path, headers)
            passed = (received == expected
                      and response_headers.get("Cache-Control") == "no-store"
                      and response_headers.get("X-Robots-Tag") == "noindex, nofollow")
            if expected == 200:
                marker = ALLOW_PATHS[path]
                passed &= (marker in body and response_headers.get("X-Spike") == "codygallery-sp01")
            else:
                passed &= not body
            results.append({"case": name, "expected": expected,
                            "actual": received, "passed": bool(passed)})

    with probe_servers(token, public_host="probe.example-tailnet.ts.net") as port:
        for name, host, expected in (
            ("exact_public_host", "probe.example-tailnet.ts.net", 200),
            ("exact_public_host_tls_port", "probe.example-tailnet.ts.net:443", 200),
            ("other_tailnet_host", "other.example-tailnet.ts.net", 421),
        ):
            received, body, headers = probe_http(port, "GET", "/healthz/",
                                                 {TOKEN_HEADER: token, "Host": host})
            results.append({"case": name, "expected": expected,
                            "actual": received,
                            "passed": (received == expected and
                                       (expected != 200 or b'"ok"' in body))})

    report = {
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if all(item["passed"] for item in results) else "FAIL",
        "scope": "localhost only, synthetic Django WSGI, no Funnel or external access",
        "checks": results,
        "probe_token_persisted": False,
        "public_host_configured": False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "serve"), default="smoke")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--port", type=int, default=18889)
    parser.add_argument("--public-host")
    parser.add_argument("--duration", type=int, default=600)
    args = parser.parse_args()
    if args.mode == "smoke":
        if not args.output:
            parser.error("--output required for smoke")
        result = smoke(args.output)
        print(f"LOCAL_FUNNEL_PREFLIGHT={result['status']} {sum(x['passed'] for x in result['checks'])}/{len(result['checks'])}")
        return 0 if result["status"] == "PASS" else 2
    if not (1 <= args.port <= 65535) or not (1 <= args.duration <= 1800):
        parser.error("port or duration outside safe range")
    if not args.public_host:
        parser.error("--public-host required for serve mode")
    secret = os.environ.get("SP01_FUNNEL_TOKEN", "")
    with probe_servers(secret, args.port, args.public_host):
        print("LOCAL_ONLY_PROBE_READY", flush=True)
        end = time.monotonic() + args.duration
        while time.monotonic() < end:
            time.sleep(min(1, end - time.monotonic()))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        print(f"BLOCKED: {type(exc).__name__}")
        raise SystemExit(2) from None
