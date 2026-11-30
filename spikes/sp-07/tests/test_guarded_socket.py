"""소유한 127.0.0.1 일회용 서버로 실제 socket 응답 상한을 검증한다.

이 테스트는 의도적으로 direct_request만 직접 호출한다.
guarded_fetch는 모든 사설 IP를 먼저 거부하므로 이 서버에 접속할 수 없다.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import sys
from threading import Thread
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guarded_http import GuardError, MAX_BYTES, direct_request, guarded_fetch


class ControlledHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/large":
            self.send_response(200)
            self.send_header("Content-Length", str(MAX_BYTES + 1))
            self.end_headers()
            return
        if self.path == "/slow":
            self.send_response(200)
            self.send_header("Connection", "close")
            self.end_headers()
            for _ in range(15):
                try:
                    self.wfile.write(b"x" * 10)
                    self.wfile.flush()
                except OSError:
                    break
                time.sleep(0.12)
            return
        payload = b"owned-fixture-ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


@pytest.fixture
def own_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), ControlledHandler)
    server.daemon_threads = True
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def direct(own_server, path, seconds=3):
    return direct_request(
        "http", "owned-fixture.example.invalid", own_server, path,
        (socket.AF_INET, "127.0.0.1"),
        time.monotonic() + seconds, time.monotonic,
    )


def test_actual_small_response_is_read(own_server):
    response = direct(own_server, "/ok")
    assert response.status == 200
    assert response.body == b"owned-fixture-ok"


def test_actual_large_content_length_rejected(own_server):
    with pytest.raises(GuardError, match="response_too_large"):
        direct(own_server, "/large")


def test_actual_slow_stream_rejected_by_total_deadline(own_server):
    with pytest.raises(GuardError, match="deadline_exceeded"):
        direct(own_server, "/slow", seconds=0.4)


def test_public_guard_never_connects_to_loopback_fixture(own_server):
    with pytest.raises(GuardError, match="invalid_url"):
        guarded_fetch(f"http://127.0.0.1:{own_server}/ok")
