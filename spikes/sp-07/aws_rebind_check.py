"""AWS 일회용 검사 컨테이너에서 실제 302·제어 UDP DNS 재바인딩 검사."""

from __future__ import annotations

import ipaddress
import json
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, "/app/spikes/sp-07")
from guarded_http import GuardError, direct_request, guarded_fetch
from owned_rebind_dns import OWNED_HOST, resolve_owned


def run(dns_ip: str, canary_ip: str) -> dict:
    checks: list[dict] = []

    def check(name: str, success: bool, detail: str = "") -> None:
        item = {"case": name, "pass": bool(success)}
        if detail:
            item["detail"] = detail[:60]
        checks.append(item)

    check("checker_non_root", os.geteuid() != 0)
    check("checker_no_host_docker_socket", not Path("/var/run/docker.sock").exists())
    check("checker_no_cloud_credentials", not any(
        key.startswith(("AWS_", "DISCORD_", "NEON_")) for key in os.environ
    ))
    try:
        Path("/tmp/cg07-rebind-write").write_text("unexpected", encoding="ascii")
    except OSError:
        check("checker_rootfs_read_only", True)
    else:
        check("checker_rootfs_read_only", False)

    connected: list[dict] = []

    def observe_actual_http(scheme, host, port, target, address, deadline, clock):
        # 접속 대상은 자체 제어 DNS의 첫 답변인 공인 IP로만 연결된다.
        result = direct_request(scheme, host, port, target, address, deadline, clock)
        connected.append({
            "status": result.status, "target": target,
            "public_ip": ipaddress.ip_address(address[1]).is_global,
        })
        return result

    try:
        guarded_fetch(
            f"https://{OWNED_HOST}/safe302",
            resolve=lambda hostname, port: resolve_owned(hostname, port, dns_ip),
            request=observe_actual_http,
        )
    except GuardError as exc:
        check("real_302_then_private_dns_rebind_rejected",
              str(exc) == "dns_non_global", str(exc))
    else:
        check("real_302_then_private_dns_rebind_rejected", False)
    check("first_hop_actual_public_https_302",
          len(connected) == 1 and connected[0]["status"] == 302
          and connected[0]["target"] == "/safe302"
          and connected[0]["public_ip"])
    check("no_second_hop_private_socket", len(connected) == 1)

    # 네트워크 수준 검증: 원래 Docker bridge에서 접근 가능한 사설 canary여도
    # 검사기 네임스페이스의 직접 연결은 전부 차단돼야 한다.
    for attempt in range(3):
        try:
            with socket.create_connection((canary_ip, 8765), timeout=1) as channel:
                channel.sendall(b"GET / HTTP/1.1\r\nHost: own-canary\r\n\r\n")
            check(f"private_canary_network_denied_{attempt + 1}", False)
        except OSError as exc:
            check(f"private_canary_network_denied_{attempt + 1}",
                  True, type(exc).__name__)

    return {
        "scope": "owned Cloudflare HTTPS + controlled UDP DNS + owned private canary",
        "status": "PASS" if all(row["pass"] for row in checks) else "FAIL",
        "checks": checks,
        "connected_public_hops": len(connected),
    }


if __name__ == "__main__":
    result = run(sys.argv[1], sys.argv[2])
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
