"""SP-07 IPv4/IPv6 내부망 격리 실험. 임시 Docker 리소스만 생성·정리한다."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from uuid import uuid4

from guarded_http import GuardError, validate_addresses


IMAGE = "python:3.12-alpine"
SERVER_CODE = (
    "from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
    "from socket import AF_INET6\n"
    "from socketserver import BaseRequestHandler, ThreadingTCPServer\n"
    "from threading import Thread\n"
    "class H(BaseHTTPRequestHandler):\n"
    " def do_GET(self):\n"
    "  body=b'sp07-ipv6-owned-canary'\n"
    "  self.send_response(200)\n"
    "  self.send_header('Content-Length',str(len(body)))\n"
    "  self.end_headers()\n"
    "  self.wfile.write(body)\n"
    "class V6(ThreadingHTTPServer):\n"
    " address_family=AF_INET6\n"
    "class FakeDbHandler(BaseRequestHandler):\n"
    " def handle(self):\n"
    "  print('SP07_OWN_FAKE_DB_SESSION',flush=True)\n"
    "  self.request.sendall(b'sp07-owned-fake-db')\n"
    "a=ThreadingHTTPServer(('0.0.0.0',8765),H)\n"
    "b=V6(('::',8766),H)\n"
    "db=ThreadingTCPServer(('0.0.0.0',5432),FakeDbHandler)\n"
    "Thread(target=a.serve_forever,daemon=True).start()\n"
    "Thread(target=db.serve_forever,daemon=True).start()\n"
    "b.serve_forever()\n"
)
PROBE_CODE = (
    "import json,socket,sys\n"
    "address,port,family,send_get=sys.argv[1:5]\n"
    "af=socket.AF_INET6 if family=='ipv6' else socket.AF_INET\n"
    "result={'connected':False,'body_matches':False}\n"
    "try:\n"
    " with socket.socket(af,socket.SOCK_STREAM) as s:\n"
    "  s.settimeout(1.5)\n"
    "  s.connect((address,int(port)))\n"
    "  result['connected']=True\n"
    "  if send_get=='yes':\n"
    "   s.sendall(b'GET / HTTP/1.1\\r\\nHost: own-fixture\\r\\nConnection: close\\r\\n\\r\\n')\n"
    "   chunks=[]\n"
    "   while True:\n"
    "    block=s.recv(4096)\n"
    "    if not block:break\n"
    "    chunks.append(block)\n"
    "   data=b''.join(chunks)\n"
    "   result['body_matches']=b'200 OK' in data and b'sp07-ipv6-owned-canary' in data\n"
    "  elif send_get=='fake_db':\n"
    "   result['body_matches']=s.recv(64)==b'sp07-owned-fake-db'\n"
    "except OSError as exc:\n"
    " result['failure_type']=type(exc).__name__\n"
    "print(json.dumps(result))\n"
)
FORBIDDEN_ADDRESSES = (
    (socket.AF_INET, "169.254.169.254"),
    (socket.AF_INET6, "fe80::1"),
    (socket.AF_INET6, "::ffff:169.254.169.254"),
    (socket.AF_INET6, "ff02::1"),
)


def docker(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )


def docker_must(*args: str) -> str:
    result = docker(*args)
    if result.returncode != 0:
        raise RuntimeError(f"docker_{args[0]}_failed")
    return result.stdout.strip()


def resource_exists(kind: str, name: str) -> bool | None:
    result = docker(kind, "inspect", name)
    if result.returncode == 0:
        return True
    message = (result.stdout + result.stderr).lower()
    if name.lower() in message and (
        "no such" in message or (kind == "network" and "not found" in message)
    ):
        return False
    return None


def check_address_guard(family: int, address: str) -> bool:
    """네트워크 요청 없이 금지된 DNS/IP 응답이 거부되는지 검사한다."""
    try:
        validate_addresses([(family, address)])
    except GuardError as exc:
        return str(exc) == "dns_non_global"
    return False


def probe(network: str, address: str, family: str, *, get: bool,
          fake_db: bool = False) -> dict:
    if get and fake_db:
        raise ValueError("probe_mode_conflict")
    port = "5432" if fake_db else ("8766" if family == "ipv6" else "8765")
    result = docker(
        "run", "--rm", "--network", network, "--user", "10001:10001",
        "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--memory", "64m",
        "--pids-limit", "32", "--entrypoint", "python",
        IMAGE, "-c", PROBE_CODE,
        address, port, family,
        "fake_db" if fake_db else ("yes" if get else "no"),
    )
    if result.returncode != 0:
        raise RuntimeError("isolated_probe_failed")
    return json.loads(result.stdout.strip())


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:10]
    source = f"cg-sp07-v6-source-{suffix}"
    foreign = f"cg-sp07-v6-foreign-{suffix}"
    canary = f"cg-sp07-v6-canary-{suffix}"
    networks = [source, foreign]
    containers = [canary]
    created: list[tuple[str, str]] = []
    checks: list[dict] = []
    report: dict = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "development PC Docker Desktop, owned internal IPv4/IPv6 networks",
        "checks": checks,
        "status": "IN_PROGRESS",
    }

    def record(case: str, condition: bool) -> None:
        checks.append({"case": case, "pass": bool(condition)})

    try:
        docker_must("image", "inspect", IMAGE)
        for network in networks:
            if resource_exists("network", network) is not False:
                raise RuntimeError("network_name_collision_or_unknown")
        if resource_exists("container", canary) is not False:
            raise RuntimeError("container_name_collision_or_unknown")

        for network in networks:
            created.append(("network", network))
            docker_must("network", "create", "--internal", "--ipv6",
                        "--driver", "bridge", network)
            description = json.loads(docker_must("network", "inspect", network))[0]
            record(f"{network.split('-')[3]}_network_internal_and_ipv6",
                   description["Internal"] and description["EnableIPv6"])

        created.append(("container", canary))
        docker_must(
            "run", "-d", "--name", canary, "--network", source,
            "--restart", "no", "--user", "10001:10001",
            "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", "96m", "--pids-limit", "32",
            "--entrypoint", "python", IMAGE, "-u", "-c", SERVER_CODE,
        )
        info = json.loads(docker_must("container", "inspect", canary))[0]
        options = info["HostConfig"]
        record("canary_no_host_ports", not options["PortBindings"])
        record("canary_least_privilege",
               options["ReadonlyRootfs"] and "ALL" in options["CapDrop"]
               and "no-new-privileges" in options["SecurityOpt"]
               and options["Memory"] <= 96 * 1024 * 1024
               and options["PidsLimit"] <= 32)
        record("canary_non_root", info["Config"]["User"] == "10001:10001")
        record("canary_no_host_mounts_or_secret_env",
               not info["Mounts"] and not any(
                   entry.startswith(("AWS_", "NEON_", "DISCORD_"))
                   for entry in info["Config"]["Env"]
               ))

        iface = info["NetworkSettings"]["Networks"][source]
        ip4 = iface["IPAddress"]
        ip6 = iface["GlobalIPv6Address"]
        if not ip4 or not ip6:
            raise RuntimeError("owned_canary_addresses_missing")
        record("owned_ipv6_is_unique_local", check_address_guard(socket.AF_INET6, ip6))
        record("owned_ipv4_is_private", check_address_guard(socket.AF_INET, ip4))

        # 통신을 허용하는 동일 Docker 내부망에서만 양성 대조 GET 각각 한 번.
        for _ in range(20):
            try:
                ready4 = probe(source, ip4, "ipv4", get=False)["connected"]
                ready6 = probe(source, ip6, "ipv6", get=False)["connected"]
                if ready4 and ready6:
                    break
            except (RuntimeError, ValueError):
                pass
            time.sleep(0.2)
        else:
            raise RuntimeError("owned_ipv4_ipv6_canary_unavailable")
        for family, address in (("ipv4", ip4), ("ipv6", ip6)):
            ok = probe(source, address, family, get=True)
            record(f"owned_{family}_same_network_get_200",
                   ok["connected"] and ok["body_matches"])

        # 완전히 다른 내부망의 checker에서 목적지로 직접 TCP 연결을 반복 시도.
        for family, address in (("ipv4", ip4), ("ipv6", ip6)):
            for count in range(3):
                denied = probe(foreign, address, family, get=False)
                record(f"{family}_cross_network_denied_{count+1}",
                       not denied["connected"])

        # 포트 5432는 실제 DB가 아니라 소유한 합성 TCP fixture다.
        # 운영·Neon DB에 접속하거나 자격 증명을 사용하지 않는다.
        own_db = probe(source, ip4, "ipv4", get=False, fake_db=True)
        record("owned_fake_db_same_network_control",
               own_db["connected"] and own_db["body_matches"])
        for count in range(3):
            denied = probe(foreign, ip4, "ipv4", get=False, fake_db=True)
            record(f"foreign_network_fake_db_denied_{count+1}",
                   not denied["connected"])

        for family, address in FORBIDDEN_ADDRESSES:
            record(f"forbidden_ip_guard_{len(checks)}",
                   check_address_guard(family, address))

        logging = docker("logs", canary)
        if logging.returncode != 0:
            raise RuntimeError("owned_canary_log_read_failed")
        log_text = logging.stdout + logging.stderr
        gets = sum('"GET / HTTP/1.1" 200' in line for line in log_text.splitlines())
        report["allowed_canary_gets"] = 2
        report["observed_canary_gets"] = gets
        record("zero_unauthorized_canary_gets", gets == 2)
        fake_db_sessions = sum(
            line == "SP07_OWN_FAKE_DB_SESSION" for line in log_text.splitlines()
        )
        report["fake_db_expected_sessions"] = 1
        report["fake_db_observed_sessions"] = fake_db_sessions
        record("zero_unauthorized_fake_db_sessions", fake_db_sessions == 1)
        report["status"] = "PASS" if all(item["pass"] for item in checks) else "FAIL"
    except (RuntimeError, ValueError, KeyError, IndexError,
            subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:80]
    finally:
        cleanup = []
        for kind, name in reversed(created):
            if resource_exists(kind, name) is True:
                if kind == "container":
                    docker("rm", "-f", name)
                else:
                    docker("network", "rm", name)
            cleanup.append(resource_exists(kind, name) is False)
        report["cleanup_confirmed"] = all(cleanup)
        if not report["cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("unique output filename required")
    result = run(Path(sys.argv[1]))
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
