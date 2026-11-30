"""SP-07 AWS 일회용 검사 컨테이너 내부에서만 실행하는 검증 스크립트."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sys
import urllib.request

sys.path.insert(0, "/app/spikes/sp-07")
from guarded_http import GuardError, guarded_fetch


URL = "https://codygallery-sp04-20261130a.pages.dev/gallery/"
FIXTURE = Path("/app/spikes/sp-04/fixtures/v2/gallery/index.html")


def main(canary_ip: str, pinned_ip: str = "direct") -> dict:
    checks: list[dict] = []

    def record(name: str, result: bool, detail: str = "") -> None:
        checks.append({"case": name, "pass": bool(result), "detail": detail})

    record("non_root_process", os.geteuid() != 0)
    record("no_runtime_cloud_credentials", not any(
        name.startswith(("AWS_", "NEON_", "DISCORD_")) for name in os.environ
    ))
    record("host_docker_socket_absent", not Path("/var/run/docker.sock").exists())
    try:
        Path("/tmp/cg07-write-probe").write_text("should-not-exist", encoding="ascii")
    except OSError:
        record("read_only_rootfs", True)
    else:
        record("read_only_rootfs", False)
        Path("/tmp/cg07-write-probe").unlink(missing_ok=True)

    for index in range(3):
        try:
            # 기본값은 매 요청 검사 netns에서 직접 DNS를 조회하고 연결 IP를 고정한다.
            # 과거 AWS 부분 검증 결과와 비교할 때만 고정 IP 인자를 사용한다.
            if pinned_ip == "direct":
                result = guarded_fetch(URL)
            else:
                result = guarded_fetch(
                    URL, resolve=lambda host, port: [(socket.AF_INET, pinned_ip)],
                )
            expected = FIXTURE.read_bytes()
            ok = (result.final_status == 200 and result.redirect_count == 0
                  and sha256(result.body).digest() == sha256(expected).digest())
            record(f"owned_https_pinned_{index+1}", ok)
        except GuardError as exc:
            record(f"owned_https_pinned_{index+1}", False, str(exc))

    # 이 IP는 이번에 생성한 격리 canary에 속하며 실제 AWS metadata IP가 아니다.
    # 기본 Docker bridge라면 연결할 수 있는 개인 주소지만 전용 netns egress가 거부해야 한다.
    for index in range(3):
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f"http://{canary_ip}:8765/", timeout=2) as response:
                response.read(100)
            record(f"private_canary_denied_{index+1}", False)
        except Exception as exc:
            record(f"private_canary_denied_{index+1}", True, type(exc).__name__)

    # 실제로 사설 목적지에 연결하지 않고 resolver 교체를 합성해 fail-closed를 재확인한다.
    attempts = []

    def invalid_connect(*args):
        attempts.append("unexpected")
        raise RuntimeError("unexpected_connection")

    try:
        guarded_fetch(
            "https://synthetic.example.invalid/",
            resolve=lambda host, port: [(socket.AF_INET, canary_ip)],
            request=invalid_connect,
        )
    except GuardError as exc:
        record("private_dns_fail_closed", str(exc) == "dns_non_global"
               and not attempts)
    else:
        record("private_dns_fail_closed", False)

    return {
        "scope": "AWS EC2 isolated Docker checker only; owned Pages + canary",
        "checks": checks,
        "passed": sum(item["pass"] for item in checks),
        "total": len(checks),
        "status": "PASS" if all(item["pass"] for item in checks) else "FAIL",
    }


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "direct"),
                     ensure_ascii=False))
