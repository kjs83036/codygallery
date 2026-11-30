"""소유 Pages 실제 HTTPS 절대 302와 사설 DNS 목적지의 연결 전 차단 검사."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sys
import urllib.request

sys.path.insert(0, "/app/spikes/sp-07")
from guarded_http import GuardError, direct_request, guarded_fetch, system_resolve


PREVIEW = "https://sp07-absolute-20261130.codygallery-sp04-20261130a.pages.dev/absolute-target"
DESTINATION = "https://codygallery-sp04-20261130a.pages.dev/gallery/"
DEST_HOST = "codygallery-sp04-20261130a.pages.dev"
PREVIEW_HOST = "sp07-absolute-20261130.codygallery-sp04-20261130a.pages.dev"
FIXTURE = Path("/app/fixture/v2/index.html")


def run(canary_ip: str) -> dict:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        item = {"case": name, "pass": bool(ok)}
        if detail and not ok:
            item["failure_code"] = detail[:80]
        checks.append(item)

    check("checker_nonroot", hasattr(os, "geteuid") and os.geteuid() != 0)
    check("checker_no_docker_socket", not Path("/var/run/docker.sock").exists())
    check("checker_no_cloud_credentials", not any(
        key.startswith(("AWS_", "DISCORD_", "NEON_")) for key in os.environ
    ))
    try:
        Path("/tmp/cg-sp07-absolute-write").write_text("not allowed", encoding="ascii")
    except OSError:
        check("checker_readonly_rootfs", True)
    else:
        check("checker_readonly_rootfs", False)

    # 네트워크 경계의 양성 대조: 같은 bridge에서 canary가 실제로 도달 가능.
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{canary_ip}:8765/", timeout=3) as response:
            control = response.status == 200 and response.read(256) == b"owned-private-canary"
        check("owned_canary_positive_control", control)
    except OSError as exc:
        check("owned_canary_positive_control", False, type(exc).__name__)

    real_hops: list[tuple[str, int, str]] = []

    def record_http(scheme, host, port, target, address, deadline, clock):
        response = direct_request(scheme, host, port, target, address, deadline, clock)
        real_hops.append((host, response.status, response.headers.get("location", "")))
        return response

    expected = FIXTURE.read_bytes()
    try:
        response = guarded_fetch(PREVIEW, request=record_http)
        check("real_public_to_public_absolute_redirect",
              response.final_status == 200 and response.redirect_count == 1
              and sha256(response.body).digest() == sha256(expected).digest()
              and len(real_hops) == 2)
    except GuardError as exc:
        check("real_public_to_public_absolute_redirect", False, str(exc))
    check("public_https_location_is_real_absolute",
          bool(real_hops) and real_hops[0] == (PREVIEW_HOST, 302, DESTINATION))

    malicious_hops: list[tuple[str, int, str]] = []
    dns_hosts: list[str] = []

    def control_resolve(host: str, port: int):
        dns_hosts.append(host)
        if host == PREVIEW_HOST:
            return system_resolve(host, port)
        if host == DEST_HOST:
            return [(socket.AF_INET, canary_ip)]
        raise GuardError("unexpected_destination_hostname")

    def observe_http(scheme, host, port, target, address, deadline, clock):
        response = direct_request(scheme, host, port, target, address, deadline, clock)
        malicious_hops.append((host, response.status, response.headers.get("location", "")))
        return response

    try:
        guarded_fetch(PREVIEW, resolve=control_resolve, request=observe_http)
    except GuardError as exc:
        check("actual_302_private_dns_denied_before_connect",
              str(exc) == "dns_non_global", str(exc))
    else:
        check("actual_302_private_dns_denied_before_connect", False)
    check("actual_302_absolute_location_checked_again",
          malicious_hops == [(PREVIEW_HOST, 302, DESTINATION)]
          and dns_hosts == [PREVIEW_HOST, DEST_HOST])
    check("no_private_destination_http_request", len(malicious_hops) == 1)
    return {
        "status": "PASS" if all(item["pass"] for item in checks) else "FAIL",
        "checks": checks,
        "safe_public_hops": len(real_hops),
        "rebinding_first_hops": len(malicious_hops),
        "scope": "local Linux Docker, actual owned Cloudflare HTTPS absolute 302; controlled second-hop private DNS",
    }


if __name__ == "__main__":
    result = run(sys.argv[1])
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
