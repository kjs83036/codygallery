"""AWS 기존 EC2에서 전용 Docker netns egress 차단 실험 후 생성 자원 정리.

sudo는 새 실험 네트워크/컨테이너 및 전용 검사 컨테이너 netns에만 사용한다.
호스트 iptables, 기존 앱·네트워크·이미지, AWS 제어면은 변경하지 않는다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import ipaddress
import socket
import subprocess
import sys
import time
from uuid import uuid4


IMAGE = "codygallery-sp01:aws-001"
SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
PRIVATE_RANGES = (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
    "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
    "192.0.0.0/24", "192.0.2.0/24", "198.18.0.0/15",
    "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
)
SERVER_CODE = (
    "from http.server import BaseHTTPRequestHandler,HTTPServer\n"
    "class H(BaseHTTPRequestHandler):\n"
    " def do_GET(self):\n"
    "  self.send_response(200)\n"
    "  self.end_headers()\n"
    "  self.wfile.write(b'aws-cg07-own-canary')\n"
    "HTTPServer(('0.0.0.0',8765),H).serve_forever()\n"
)


def cmd(*args: str, timeout: int = 30, required: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["sudo", "-n", *args], text=True, capture_output=True,
        timeout=timeout, encoding="utf-8", errors="replace",
    )
    if required and result.returncode != 0:
        raise RuntimeError(f"{args[0]}_{args[1] if len(args)>1 else ''}_failed")
    return result


def docker(*args: str, **options) -> subprocess.CompletedProcess:
    return cmd("docker", *args, **options)


def netfilter(pid: int, binary: str, *args: str) -> None:
    cmd("nsenter", "-t", str(pid), "-n", binary, *args)


def resource_state(kind: str, name: str) -> bool | None:
    result = docker(kind, "inspect", name, required=False)
    if result.returncode == 0:
        return True
    combined = (result.stderr + result.stdout).lower()
    if name.lower() in combined and (
        "no such" in combined or (kind == "network" and "not found" in combined)
    ):
        return False
    return None


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:10]
    network = f"cg-sp07-aws-net-{suffix}"
    canary = f"cg-sp07-aws-canary-{suffix}"
    checker = f"cg-sp07-aws-check-{suffix}"
    created: list[tuple[str, str]] = []
    checks: list[dict] = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": "AWS Seoul existing EC2, isolated test Docker bridge",
        "firewall_scope": "checker netns OUTPUT only; no host firewall edits",
        "status": "IN_PROGRESS",
        "checks": checks,
    }

    def check(name: str, passed: bool, detail: str = "") -> None:
        row = {"case": name, "pass": bool(passed)}
        if detail and not passed:
            row["failure_code"] = detail[:80]
        checks.append(row)

    try:
        pre = docker("ps", "--format", "{{.Names}}").stdout.splitlines()
        if "codygallery-sp01" not in pre:
            raise RuntimeError("existing_app_not_running")
        if docker("image", "inspect", IMAGE).returncode != 0:
            raise RuntimeError("source_image_missing")
        for kind, name in (("network", network), ("container", canary),
                           ("container", checker)):
            if resource_state(kind, name) is not False:
                raise RuntimeError("preexisting_or_unknown_resource")

        created.append(("network", network))
        docker("network", "create", "--driver", "bridge", network)

        created.append(("container", canary))
        docker(
            "run", "-d", "--name", canary, "--network", network, "--restart", "no",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "64m", "--pids-limit", "32",
            "--entrypoint", "python", IMAGE, "-u", "-c", SERVER_CODE,
        )
        info = json.loads(docker("inspect", canary).stdout)[0]
        canary_ip = info["NetworkSettings"]["Networks"][network]["IPAddress"]
        check("canary_no_published_ports",
              not info["HostConfig"]["PortBindings"])

        created.append(("container", checker))
        docker(
            "run", "-d", "--name", checker, "--network", network, "--restart", "no",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "128m", "--pids-limit", "64",
            "--mount", f"type=bind,source={SOURCE},target=/app/spikes/sp-07,readonly",
            "--mount", f"type=bind,source={ROOT / 'sp-06'},target=/app/spikes/sp-06,readonly",
            "--mount", f"type=bind,source={ROOT / 'sp-04' / 'fixtures' / 'v2' / 'gallery'},target=/app/spikes/sp-04/fixtures/v2/gallery,readonly",
            "--entrypoint", "python", IMAGE, "-u", "-c",
            "import time; time.sleep(160)",
        )
        metadata = json.loads(docker("inspect", checker).stdout)[0]
        pid = int(metadata["State"]["Pid"])
        if pid <= 1:
            raise RuntimeError("checker_pid_invalid")
        # Amazon Linux 기본 사용자에게 /proc/1/ns/net 직접 조회가 허용되지 않는다.
        # 이미 승인된 sudo -n으로 읽기 전용 stat만 수행한다.
        host_ns = cmd("stat", "-Lc", "%i", "/proc/1/ns/net").stdout.strip()
        checker_ns = cmd("stat", "-Lc", "%i", f"/proc/{pid}/ns/net").stdout.strip()
        if host_ns == checker_ns:
            raise RuntimeError("checker_network_namespace_equals_host")
        check("network_namespace_distinct_from_host", True)
        conf = metadata["HostConfig"]
        check("checker_no_published_ports", not conf["PortBindings"])
        check("checker_least_privilege",
              conf["ReadonlyRootfs"] is True and "ALL" in conf["CapDrop"]
              and "no-new-privileges" in conf["SecurityOpt"])
        check("checker_isolated_network",
              list(metadata["NetworkSettings"]["Networks"]) == [network])

        # 타이밍 전에 독립 컨테이너의 자체 canary GET 양성 대조 1건만 수행한다.
        # 서버 준비 HEAD 대조는 GET 로그 집계에 포함되지 않는다.
        ready_script = (
            "import urllib.request,sys\n"
            "u='http://'+sys.argv[1]+':8765/'\n"
            "with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(u,timeout=2) as r:\n"
            " assert r.status==200 and r.read(100)==b'aws-cg07-own-canary'\n"
        )
        # canary는 시작 직후 포트가 준비되지 않을 수 있다.
        for _ in range(20):
            ready = docker(
                "run", "--rm", "--network", network, "--read-only",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--memory", "64m", "--pids-limit", "32",
                "--entrypoint", "python", IMAGE, "-c", ready_script, canary_ip,
                required=False,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("owned_canary_unavailable")
        check("same_bridge_canary_control_reachable", True)

        # 필터 정책은 /proc/<checker pid>/ns/net 안에서만 설정한다.
        # Docker 내장 DNS 127.0.0.11은 NAT를 거쳐 임의 포트로 변환될 수 있다.
        # DNS의 목적지 IP 전체만 허용하고 다른 루프백/사설 주소는 뒤에서 차단한다.
        netfilter(pid, "iptables", "-P", "OUTPUT", "DROP")
        netfilter(pid, "ip6tables", "-P", "OUTPUT", "DROP")
        for protocol in ("udp", "tcp"):
            netfilter(pid, "iptables", "-A", "OUTPUT", "-p", protocol, "-d",
                      "127.0.0.11", "-j", "ACCEPT")
        for cidr in PRIVATE_RANGES:
            netfilter(pid, "iptables", "-A", "OUTPUT", "-d", cidr, "-j", "REJECT")
        netfilter(pid, "iptables", "-A", "OUTPUT", "-p", "tcp",
                  "-m", "multiport", "--dports", "443,8765", "-j", "ACCEPT")

        check("metadata_link_local_cidr_blocked",
              cmd("nsenter", "-t", str(pid), "-n", "iptables", "-C",
                  "OUTPUT", "-d", "169.254.0.0/16", "-j", "REJECT",
                  required=False).returncode == 0)
        check("ipv6_egress_default_drop",
              "-P OUTPUT DROP" in cmd("nsenter", "-t", str(pid),
                                       "-n", "ip6tables", "-S", "OUTPUT").stdout)
        check("checker_ipv4_egress_default_drop",
              "-P OUTPUT DROP" in cmd("nsenter", "-t", str(pid),
                                       "-n", "iptables", "-S", "OUTPUT").stdout)

        # 기본 DROP netns 안의 Docker embedded DNS가 시간 초과되는 현상 확인.
        # 본인 소유 고정 HTTPS fixture를 호스트에서 사전 조회해 실제 연결 경로만
        # 분리 검증한다. 이 결과를 실제 checker DNS 07-C 합격으로 기록하지 않는다.
        answers = socket.getaddrinfo(
            "codygallery-sp04-20261130a.pages.dev", 443,
            family=socket.AF_INET, type=socket.SOCK_STREAM,
        )
        public_ips = [item[4][0] for item in answers
                      if ipaddress.ip_address(item[4][0]).is_global]
        if not public_ips:
            raise RuntimeError("owned_fixture_host_dns_public_address_missing")
        pinned_ip = public_ips[0]
        check("host_resolved_owned_public_ipv4", True)
        report["checker_dns_mode"] = "host_pre_resolved_owned_fixture_only"

        job = docker("exec", checker, "python",
                     "/app/spikes/sp-07/aws_07f_check.py", canary_ip, pinned_ip,
                     required=False, timeout=70)
        if job.returncode != 0:
            report["checker_failure"] = "docker_exec_failed"
            raise RuntimeError("checker_execution_failed")
        scanned = json.loads(job.stdout.strip())
        for row in scanned["checks"]:
            check(row["case"], row["pass"], row.get("detail", ""))

        logs = docker("logs", canary)
        canary_lines = (logs.stdout + logs.stderr).splitlines()
        total_gets = sum('"GET / HTTP/1.1"' in line for line in canary_lines)
        report["canary_observed_gets"] = total_gets
        check("canary_only_control_get", total_gets == 1)
        check("original_app_remains_running",
              "codygallery-sp01" in docker("ps", "--format", "{{.Names}}").stdout.splitlines())
        report["status"] = "PASS" if all(row["pass"] for row in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, KeyError, IndexError,
            json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:80]
    finally:
        cleanup = []
        for kind, name in reversed(created):
            if resource_state(kind, name) is True:
                if kind == "container":
                    docker("rm", "-f", name, required=False)
                else:
                    docker("network", "rm", name, required=False)
            cleanup.append(resource_state(kind, name) is False)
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
        raise SystemExit("output file required")
    summary = run(Path(sys.argv[1]))
    print(json.dumps({"status": summary["status"],
                      "passed": sum(item["pass"] for item in summary["checks"]),
                      "total": len(summary["checks"]),
                      "cleanup_confirmed": summary["cleanup_confirmed"],
                      "failure_code": summary.get("failure_code")}, ensure_ascii=False))
    raise SystemExit(0 if summary["status"] == "PASS" else 2)
