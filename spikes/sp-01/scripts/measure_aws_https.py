"""EC2 루프백 합성 API에 임시 HTTPS Quick Tunnel을 붙여 30회씩 실측 후 정리한다.

Cloudflare의 랜덤 URL과 일회용 접근 토큰은 파일·Git·표준 출력에 남기지 않는다.
실험 중 임시 프록시는 허용 경로 GET만 전달하고 나머지는 거부한다.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
import queue
import re
import secrets
import ssl
import statistics
import subprocess
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


PROXY_SOURCE = r'''
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen

TOKEN = __TOKEN__
PID_FILE = Path("/tmp/codygallery-sp01-https-proxy.pid")
ALLOWED = {"/healthz/", "/probe/", "/readyz/"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.headers.get("X-Spike-Probe-Token", "") != TOKEN:
            self.send_response(403)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        if self.path not in ALLOWED:
            self.send_response(404)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        try:
            target = Request("http://127.0.0.1:8000" + self.path,
                             headers={"Host": "127.0.0.1:8000"})
            with urlopen(target, timeout=8) as upstream:
                body = upstream.read(32769)
                if len(body) > 32768:
                    self.send_error(502)
                    return
                self.send_response(upstream.status)
                self.send_header("Content-Type", upstream.headers.get("Content-Type", "text/plain"))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Spike", upstream.headers.get("X-Spike", ""))
                self.send_header("X-Spike-Server-UTC", upstream.headers.get("X-Spike-Server-UTC", ""))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        except Exception:
            self.send_error(502)


handle = os.open(str(PID_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
os.write(handle, str(os.getpid()).encode("ascii"))
os.close(handle)
try:
    server = HTTPServer(("127.0.0.1", 18080), Handler)
    server.timeout = 1
    print("PROXY_READY", flush=True)
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        server.handle_request()
finally:
    if PID_FILE.exists():
        PID_FILE.unlink()
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--key-file", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def ssh(args: argparse.Namespace, command: str) -> list[str]:
    return [
        "ssh", "-T", "-i", str(args.key_file), "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
        f"ec2-user@{args.host}", command,
    ]


def collect_lines(process: subprocess.Popen, events: queue.Queue[str]) -> None:
    if process.stdout is not None:
        for line in process.stdout:
            events.put(line.rstrip("\r\n"))


def wait_for(events: queue.Queue[str], process: subprocess.Popen,
             condition, timeout_seconds: int) -> str:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if process.poll() is not None and events.empty():
            raise RuntimeError("remote_process_exited_early")
        try:
            line = events.get(timeout=min(1.0, max(0.01, deadline - time.monotonic())))
        except queue.Empty:
            continue
        result = condition(line)
        if result:
            return result
    raise TimeoutError("remote_startup_timeout")


def request(url: str, token: str | None, context: ssl.SSLContext,
            expected: bytes = b"") -> tuple[int | None, float, str]:
    headers = {"Cache-Control": "no-cache"}
    if token:
        headers["X-Spike-Probe-Token"] = token
    operation = Request(url, headers=headers)
    start = time.perf_counter()
    try:
        with urlopen(operation, timeout=25, context=context) as response:
            body = response.read(32769)
            status = response.status
            marker = response.headers.get("X-Spike", "")
            is_ok = (status == 200 and marker == "codygallery-sp01" and expected in body
                     and len(body) <= 32768)
            return status, round((time.perf_counter() - start) * 1000, 3), "PASS" if is_ok else "FAIL"
    except HTTPError as error:
        return error.code, round((time.perf_counter() - start) * 1000, 3), "HTTP_ERROR"
    except (OSError, URLError):
        return None, round((time.perf_counter() - start) * 1000, 3), "TRANSPORT_ERROR"


def cleanup(args: argparse.Namespace, tunnel: subprocess.Popen | None,
            proxy: subprocess.Popen | None) -> tuple[bool, bool]:
    # 서버에 생성한 컨테이너와 PID 파일만 대상으로 한다.
    stop = subprocess.run(
        ssh(args, "sudo -n docker stop codygallery-sp01-https-spike"),
        capture_output=True, text=True, timeout=30,
    ) if tunnel is not None else None
    stop_ok = stop is not None and stop.returncode == 0

    proxy_stop = subprocess.run(
        ssh(args, 'if test -f /tmp/codygallery-sp01-https-proxy.pid; then kill -TERM "$(cat /tmp/codygallery-sp01-https-proxy.pid)"; rm -f /tmp/codygallery-sp01-https-proxy.pid; fi'),
        capture_output=True, text=True, timeout=20,
    ) if proxy is not None else None
    proxy_stop_ok = proxy_stop is not None and proxy_stop.returncode == 0
    for process in (tunnel, proxy):
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    return stop_ok, proxy_stop_ok


def extract_url(line: str) -> str:
    match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line.lower())
    return match.group(0) if match else ""


def main() -> int:
    args = parse_args()
    if args.output.exists() or not args.key_file.is_file() or not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", args.host):
        raise ValueError("invalid_args_or_output_exists")
    token = secrets.token_urlsafe(32)
    proxy_program = PROXY_SOURCE.replace("__TOKEN__", repr(token))
    tunnel = None
    proxy = None
    result = 2
    stop_ok = proxy_stop_ok = False
    try:
        present = subprocess.run(
            ssh(args, "sudo -n docker container inspect codygallery-sp01-https-spike >/dev/null 2>&1"),
            capture_output=True, timeout=15,
        )
        if present.returncode == 0:
            raise RuntimeError("probe_container_already_exists")

        proxy = subprocess.Popen(
            ssh(args, "python3 -u -"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        )
        assert proxy.stdin is not None
        proxy.stdin.write(proxy_program)
        proxy.stdin.close()
        proxy_events: queue.Queue[str] = queue.Queue()
        threading.Thread(target=collect_lines, args=(proxy, proxy_events), daemon=True).start()
        wait_for(proxy_events, proxy, lambda line: "PROXY_READY" if line == "PROXY_READY" else "", 25)

        tunnel_command = (
            "sudo -n docker run --rm --name codygallery-sp01-https-spike "
            "--network host --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m "
            "--cap-drop ALL --security-opt no-new-privileges --pids-limit 64 "
            "--memory 128m --cpus 0.5 cloudflare/cloudflared:2026.11.0 "
            "tunnel --no-autoupdate --url http://127.0.0.1:18080"
        )
        tunnel = subprocess.Popen(
            ssh(args, tunnel_command), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        )
        tunnel_events: queue.Queue[str] = queue.Queue()
        threading.Thread(target=collect_lines, args=(tunnel, tunnel_events), daemon=True).start()
        public_url = wait_for(
            tunnel_events, tunnel, extract_url, 120,
        )
        if urlsplit(public_url).scheme != "https":
            raise RuntimeError("unexpected_tunnel_scheme")

        context = ssl.create_default_context()
        # DNS 전파 전에 나오는 일시적인 오류는 사전 확인에서만 재시도한다.
        for attempt in range(4):
            blocked_status, _, _ = request(public_url + "/healthz/", None, context)
            if blocked_status == 403:
                break
            time.sleep(1 + attempt)
        if blocked_status != 403:
            raise RuntimeError("anonymous_access_not_blocked")
        missing_status, _, _ = request(public_url + "/unknown/", token, context)
        if missing_status != 404:
            raise RuntimeError("unknown_route_not_blocked")

        samples = []
        for case, expected in (("healthz", b'"ok"'), ("probe", b"Django probe")):
            for index in range(30):
                at = datetime.now(timezone.utc).isoformat()
                status, duration_ms, outcome = request(
                    public_url + ("/healthz/" if case == "healthz" else "/probe/"),
                    token, context, expected,
                )
                samples.append({"case": case, "index": index + 1, "started_at_utc": at,
                                "http_status": status, "duration_ms": duration_ms, "outcome": outcome})
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(samples[0].keys()))
            writer.writeheader()
            writer.writerows(samples)

        for case in ("healthz", "probe"):
            ordered = sorted(s["duration_ms"] for s in samples if s["case"] == case)
            print(f"HTTPS {case}: n=30, p50={statistics.median(ordered):.3f}ms, p95={ordered[28]:.3f}ms, max={ordered[-1]:.3f}ms")
        print(f"HTTPS_TLS_VERIFIED=true, ANON_403=true, UNKNOWN_404=true, PASS={sum(s['outcome']=='PASS' for s in samples)}/60")
        print(f"OUTPUT={args.output}")
        result = 0 if all(s["outcome"] == "PASS" for s in samples) else 2
    finally:
        stop_ok, proxy_stop_ok = cleanup(args, tunnel, proxy)
        print(f"CLEANUP_TUNNEL={'PASS' if stop_ok else 'NOT_CONFIRMED'}, PROXY={'PASS' if proxy_stop_ok else 'NOT_CONFIRMED'}")
    return result if stop_ok and proxy_stop_ok else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, TimeoutError, subprocess.SubprocessError) as error:
        print(f"BLOCKED: {type(error).__name__}: {error}")
        raise SystemExit(2)
