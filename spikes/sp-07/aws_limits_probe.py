"""독립 Linux Docker(--network none)에서 시간·본문·동시성 상한 실증."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import threading
import time

from guarded_http import (
    ConcurrencyGate, GuardError, HopResponse, MAX_BYTES, MAX_SECONDS,
    direct_request, guarded_fetch,
)


class OwnedLimitsHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/big-header":
            self.send_response(200)
            self.send_header("Content-Length", str(MAX_BYTES + 1))
            self.send_header("Connection", "close")
            self.end_headers()
            return
        if self.path == "/big-stream":
            self.send_response(200)
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(b"X" * (MAX_BYTES + 1))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if self.path == "/slow":
            self.send_response(200)
            self.send_header("Connection", "close")
            self.end_headers()
            for _ in range(20):
                try:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
                time.sleep(0.2)
            return
        body = b"owned-local-test"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *args) -> None:
        pass


def run() -> dict:
    checks: list[dict] = []

    def record(case: str, good: bool, detail: str = "") -> None:
        entry = {"case": case, "pass": bool(good)}
        if detail:
            entry["detail"] = detail[:72]
        checks.append(entry)

    record("worker_non_root", os.geteuid() != 0)
    record("worker_docker_socket_absent", not Path("/var/run/docker.sock").exists())
    try:
        Path("/tmp/cg07-limits-write").write_text("unexpected", encoding="utf-8")
    except OSError:
        record("worker_rootfs_read_only", True)
    else:
        record("worker_rootfs_read_only", False)

    # 자체 loopback HTTP만 사용. 네트워크 none은 호스트·VPC 접근을 차단한다.
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), OwnedLimitsHandler)
    httpd.daemon_threads = True
    service = threading.Thread(target=httpd.serve_forever, daemon=True)
    service.start()
    port = httpd.server_port

    def directly(path: str, budget: float = 3) -> HopResponse:
        return direct_request(
            "http", "self-owned.invalid", port, path,
            (socket.AF_INET, "127.0.0.1"),
            time.monotonic() + budget, time.monotonic,
        )

    try:
        try:
            success = directly("/ok")
            record("actual_own_http_small_response",
                   success.status == 200 and success.body == b"owned-local-test")
        except GuardError as exc:
            record("actual_own_http_small_response", False, str(exc))

        for case, path in (
            ("large_declared_content_length_rejected", "/big-header"),
            ("large_stream_without_length_rejected", "/big-stream"),
        ):
            try:
                directly(path)
            except GuardError as exc:
                record(case, str(exc) == "response_too_large", str(exc))
            else:
                record(case, False)

        started = time.monotonic()
        try:
            directly("/slow", budget=1.3)
        except GuardError as exc:
            elapsed = time.monotonic() - started
            record("actual_slow_http_deadline",
                   str(exc) == "deadline_exceeded" and 1 <= elapsed <= 3,
                   str(exc))
        else:
            record("actual_slow_http_deadline", False)

        # Linux 실제 monotonic을 통해 원형 프로토타입의 MAX_SECONDS 상한도 검사.
        started = time.monotonic()

        def over_budget(*_args):
            time.sleep(MAX_SECONDS + 0.15)
            return HopResponse(200, {}, b"late")

        try:
            guarded_fetch(
                "https://self-owned.invalid/late",
                resolve=lambda _host, _port: [(socket.AF_INET, "1.1.1.1")],
                request=over_budget,
            )
        except GuardError as exc:
            elapsed = time.monotonic() - started
            record("real_wall_clock_total_ten_second_limit",
                   str(exc) == "deadline_exceeded"
                   and MAX_SECONDS <= elapsed <= MAX_SECONDS + 3, str(exc))
        else:
            record("real_wall_clock_total_ten_second_limit", False)

        # 실제 Linux ThreadPool에서 동시에 2건만 실행되고 세 번째는 즉시 거부.
        gate = ConcurrencyGate()
        lock = threading.Lock()
        running = 0
        peak = 0
        started_count = 0
        both_started = threading.Event()
        release = threading.Event()

        def blocking_request(*_args):
            nonlocal running, peak, started_count
            with lock:
                running += 1
                started_count += 1
                peak = max(peak, running)
                if started_count == 2:
                    both_started.set()
            try:
                if not release.wait(3):
                    raise GuardError("test_released_too_late")
                return HopResponse(200, {}, b"ok")
            finally:
                with lock:
                    running -= 1

        options = {
            "resolve": lambda _host, _port: [(socket.AF_INET, "1.1.1.1")],
            "request": blocking_request,
        }
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(gate.fetch, "https://self-owned.invalid/", **options)
                for _ in range(2)
            ]
            ready = both_started.wait(3)
            try:
                gate.fetch(
                    "https://self-owned.invalid/",
                    resolve=options["resolve"],
                    request=lambda *_args: HopResponse(200, {}, b"unexpected"),
                )
            except GuardError as exc:
                third_rejected = str(exc) == "concurrency_limit"
            else:
                third_rejected = False
            release.set()
            results = [item.result(timeout=5) for item in futures]
        record("linux_two_slots_third_rejected",
               ready and third_rejected and peak == 2
               and all(row.final_status == 200 for row in results))

        recovered = gate.fetch(
            "https://self-owned.invalid/",
            resolve=options["resolve"],
            request=lambda *_args: HopResponse(200, {}, b"recovered"),
        )
        record("linux_slot_recovered_after_completion", recovered.body == b"recovered")
    finally:
        httpd.shutdown()
        httpd.server_close()
        service.join(timeout=3)

    return {
        "scope": "isolated Linux Docker network-none, owned loopback HTTP + real wall clock",
        "status": "PASS" if all(c["pass"] for c in checks) else "FAIL",
        "checks": checks,
        "passed": sum(c["pass"] for c in checks),
        "total": len(checks),
        "max_seconds": MAX_SECONDS,
        "max_bytes": MAX_BYTES,
        "concurrency_slots": 2,
    }


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
