"""AWS SP-07 소유 fixture의 격리 Docker DNS 경로 진단.

기존 Docker 앱 및 호스트 iptables는 변경하지 않고 임시 검사 netns만 사용한다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from aws_07f_host import IMAGE, cmd, docker, netfilter, resource_state


OWNED_HOST = "codygallery-sp04-20261130a.pages.dev"
QUERY_CODE = (
    "import socket,sys;"
    "family=socket.AF_INET if sys.argv[2]=='ipv4' else socket.AF_UNSPEC;"
    "answers=socket.getaddrinfo(sys.argv[1],443,family=family,type=socket.SOCK_STREAM);"
    "assert answers; print('DNS_OWNED_FIXTURE_OK')"
)


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:10]
    network = f"cg-sp07-dns-net-{suffix}"
    checker = f"cg-sp07-dns-check-{suffix}"
    created: list[tuple[str, str]] = []
    checks: list[dict] = []
    report: dict = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "existing AWS EC2; one disposable network and netns; owned DNS only",
        "checks": checks,
        "status": "IN_PROGRESS",
    }

    def check(name: str, expected: bool, detail: str = "") -> None:
        checks.append({"case": name, "pass": expected, "detail": detail})

    def query(variant: str = "ipv4") -> tuple[bool, str]:
        try:
            process = docker(
                "exec", checker, "python", "-c", QUERY_CODE,
                OWNED_HOST, variant,
                required=False, timeout=5,
            )
            return process.returncode == 0 and "DNS_OWNED_FIXTURE_OK" in process.stdout, (
                "success" if process.returncode == 0 else "nonzero_exit"
            )
        except subprocess.TimeoutExpired:
            return False, "timeout_5s"

    try:
        existing = docker("ps", "--format", "{{.Names}}").stdout.splitlines()
        if "codygallery-sp01" not in existing:
            raise RuntimeError("existing_app_missing")
        for kind, name in (("network", network), ("container", checker)):
            if resource_state(kind, name) is not False:
                raise RuntimeError("unexpected_existing_resource")
        created.append(("network", network))
        docker("network", "create", "--driver", "bridge", network)
        created.append(("container", checker))
        docker(
            "run", "-d", "--name", checker, "--network", network,
            "--restart", "no", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", "96m", "--pids-limit", "32",
            "--entrypoint", "python", IMAGE, "-u", "-c",
            "import time; time.sleep(110)",
        )
        config = json.loads(docker("inspect", checker).stdout)[0]
        pid = int(config["State"]["Pid"])
        if pid <= 1:
            raise RuntimeError("checker_pid_invalid")
        host_ns = cmd("stat", "-Lc", "%i", "/proc/1/ns/net").stdout.strip()
        test_ns = cmd("stat", "-Lc", "%i", f"/proc/{pid}/ns/net").stdout.strip()
        if host_ns == test_ns:
            raise RuntimeError("dangerous_shared_network_namespace")
        check("netns_distinct_from_host", True)
        if config["HostConfig"]["PortBindings"]:
            raise RuntimeError("unexpected_published_ports")

        ok, detail = query()
        check("baseline_ipv4_dns", ok, detail)
        if not ok:
            raise RuntimeError("baseline_dns_unavailable")

        netfilter(pid, "iptables", "-P", "OUTPUT", "DROP")
        netfilter(pid, "ip6tables", "-P", "OUTPUT", "DROP")
        netfilter(pid, "iptables", "-A", "OUTPUT", "-d",
                  "127.0.0.11/32", "-j", "ACCEPT")
        ok, detail = query()
        check("drop_with_local_docker_resolver_only_expected_block", not ok, detail)

        netfilter(pid, "iptables", "-I", "OUTPUT", "1",
                  "-o", "lo", "-j", "ACCEPT")
        ok, detail = query()
        check("drop_plus_loopback_interface_expected_block", not ok, detail)

        netfilter(pid, "iptables", "-I", "OUTPUT", "1",
                  "-p", "udp", "--dport", "53", "-j", "ACCEPT")
        netfilter(pid, "iptables", "-I", "OUTPUT", "1",
                  "-p", "tcp", "--dport", "53", "-j", "ACCEPT")
        ok, detail = query()
        check("drop_plus_temporary_all_dns_port_53", ok, detail)

        # 임시 모든 DNS 포트 허용을 없애고 EC2 공식 AmazonProvidedDNS만 허용.
        netfilter(pid, "iptables", "-D", "OUTPUT",
                  "-p", "udp", "--dport", "53", "-j", "ACCEPT")
        netfilter(pid, "iptables", "-D", "OUTPUT",
                  "-p", "tcp", "--dport", "53", "-j", "ACCEPT")
        for proto in ("udp", "tcp"):
            netfilter(pid, "iptables", "-I", "OUTPUT", "1",
                      "-d", "169.254.169.253/32", "-p", proto,
                      "--dport", "53", "-j", "ACCEPT")
        ok, detail = query()
        check("linklocal_amazon_dns_only_expected_block", not ok, detail)
        # 이 EC2의 AmazonProvidedDNS는 링크로컬 .253 대신 VPC+2 주소다.
        # sudo의 기존 host resolv.conf에 기록된 단일 DNS IP만 별도 허용한다.
        # 이 단계도 검사 netns에만 적용하며 호스트 OUTPUT 정책은 수정하지 않는다.
        host_servers = [
            line.split()[1] for line in
            Path("/etc/resolv.conf").read_text(encoding="utf-8").splitlines()
            if line.lstrip().startswith("nameserver ")
        ]
        if len(host_servers) != 1:
            raise RuntimeError("unexpected_host_dns_server_count")
        host_dns = ipaddress.ip_address(host_servers[0])
        if (host_dns.version != 4 or not host_dns.is_private or
                host_dns.is_loopback or host_dns.is_link_local or
                host_dns.is_multicast or host_dns.is_reserved):
            raise RuntimeError("host_vpc_dns_address_not_restricted")
        report["host_dns_class"] = "single_rfc1918_vpc_dns"
        # Amazon linklocal 테스트 규칙은 제거해 허용 대상이 혼합되지 않게 한다.
        for proto in ("udp", "tcp"):
            netfilter(pid, "iptables", "-D", "OUTPUT",
                      "-d", "169.254.169.253/32", "-p", proto,
                      "--dport", "53", "-j", "ACCEPT")
            netfilter(pid, "iptables", "-I", "OUTPUT", "1",
                      "-d", f"{host_dns}/32", "-p", proto,
                      "--dport", "53", "-j", "ACCEPT")
        ok, detail = query()
        check("drop_plus_single_vpc_dns_53_only", ok, detail)

        # 필터 OUTPUT의 VPC DNS 허용 규칙이 실제로 매칭됐는지 카운터로 확인.
        counter = cmd("nsenter", "-t", str(pid), "-n",
                      "iptables", "-vnx", "-L", "OUTPUT").stdout
        dns_counter_positive = any(
            line.split() and line.split()[0].isdigit()
            and int(line.split()[0]) > 0
            and str(host_dns) in line
            and "dpt:53" in line
            for line in counter.splitlines()
        )
        check("specific_vpc_dns_egress_counter_increased", dns_counter_positive)

        # 요청한 적이 없는 metadata 169.254.169.254 목적지의 임시 allowlist는 금지.
        full = cmd(
            "nsenter", "-t", str(pid), "-n", "iptables", "-S", "OUTPUT",
        ).stdout
        check("metadata_not_whitelisted",
              "169.254.169.254" not in full)
        # 독립된 테스트 컨테이너에만 접근하며 사용자 운영 데이터에는 관여하지 않는다.
        check("existing_app_still_running",
              "codygallery-sp01" in docker(
                  "ps", "--format", "{{.Names}}"
              ).stdout.splitlines())
        report["status"] = "PASS" if all(row["pass"] for row in checks) else "IN_PROGRESS"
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
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("output path required")
    result = run(Path(sys.argv[1]))
    print(json.dumps({
        "status": result["status"],
        "checks": [
            {"case": item["case"], "pass": item["pass"], "detail": item["detail"]}
            for item in result["checks"]
        ],
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
