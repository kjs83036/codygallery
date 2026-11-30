"""기존 EC2의 독립 Docker netns에서 자체 DNS rebind와 작업 중단을 검증한다.

호스트 전체 방화벽·기존 운영 컨테이너·AWS 보안 그룹·DB를 변경하지 않는다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from uuid import uuid4

from aws_07f_host import (
    IMAGE, PRIVATE_RANGES, SERVER_CODE, SOURCE, ROOT,
    cmd, docker, netfilter, resource_state,
)
from owned_rebind_dns import OWNED_HOST, DNS_PORT


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:10]
    network = f"cg-sp07-rb-net-{suffix}"
    canary = f"cg-sp07-rb-canary-{suffix}"
    dns = f"cg-sp07-rb-dns-{suffix}"
    checker = f"cg-sp07-rb-check-{suffix}"
    canceled = f"cg-sp07-rb-cancel-{suffix}"
    created: list[tuple[str, str]] = []
    checks: list[dict] = []
    report: dict = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "existing AWS Seoul EC2; disposable owned DNS, canary, checker, cancellation",
        "status": "IN_PROGRESS",
        "checks": checks,
    }

    def check(case: str, passed: bool, detail: str = "") -> None:
        record = {"case": case, "pass": bool(passed)}
        if detail and not passed:
            record["failure_code"] = detail[:80]
        checks.append(record)

    def create_container(name: str, memory: str, limit: str, *commands: str,
                         mount: bool = False) -> dict:
        created.append(("container", name))
        args = [
            "run", "-d", "--name", name, "--network", network, "--restart", "no",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", memory, "--pids-limit", limit,
        ]
        if mount:
            args += [
                "--mount",
                f"type=bind,source={SOURCE},target=/app/spikes/sp-07,readonly",
                "--mount",
                f"type=bind,source={ROOT / 'sp-06'},target=/app/spikes/sp-06,readonly",
            ]
        docker(*args, "--entrypoint", "python", IMAGE, *commands)
        return json.loads(docker("inspect", name).stdout)[0]

    try:
        prior = docker("ps", "--format", "{{.Names}}").stdout.splitlines()
        if "codygallery-sp01" not in prior:
            raise RuntimeError("original_app_is_not_running")
        docker("image", "inspect", IMAGE)
        for kind, name in (("network", network), ("container", canary),
                           ("container", dns), ("container", checker),
                           ("container", canceled)):
            if resource_state(kind, name) is not False:
                raise RuntimeError("resource_name_collision_or_unknown")

        # 사용자 소유 Pages preview의 공인 IP만 실제 첫 HTTPS 연결에 사용한다.
        answers = socket.getaddrinfo(
            OWNED_HOST, 443, family=socket.AF_INET, type=socket.SOCK_STREAM,
        )
        public_addresses = sorted({value[4][0] for value in answers})
        safe_addresses = [
            addr for addr in public_addresses
            if ipaddress.ip_address(addr).is_global
            and not ipaddress.ip_address(addr).is_multicast
            and not ipaddress.ip_address(addr).is_reserved
        ]
        if not safe_addresses or len(safe_addresses) != len(public_addresses):
            raise RuntimeError("owned_public_dns_not_verified")
        public_ip = safe_addresses[0]
        check("host_owned_preview_public_dns", True)

        created.append(("network", network))
        docker("network", "create", "--driver", "bridge", network)

        canary_info = create_container(
            canary, "64m", "32", "-u", "-c", SERVER_CODE,
        )
        canary_ip = canary_info["NetworkSettings"]["Networks"][network]["IPAddress"]
        check("canary_without_host_ports",
              not canary_info["HostConfig"]["PortBindings"])

        dns_info = create_container(
            dns, "64m", "32", "-u",
            "/app/spikes/sp-07/owned_rebind_dns.py",
            "--public-ip", public_ip, "--private-ip", canary_ip,
            mount=True,
        )
        dns_ip = dns_info["NetworkSettings"]["Networks"][network]["IPAddress"]
        check("controlled_dns_without_host_ports",
              not dns_info["HostConfig"]["PortBindings"])

        checker_info = create_container(
            checker, "128m", "64", "-u", "-c",
            "import time; time.sleep(140)", mount=True,
        )
        pid = int(checker_info["State"]["Pid"])
        if pid <= 1:
            raise RuntimeError("checker_pid_invalid")
        host_ns = cmd("stat", "-Lc", "%i", "/proc/1/ns/net").stdout.strip()
        checker_ns = cmd("stat", "-Lc", "%i", f"/proc/{pid}/ns/net").stdout.strip()
        if host_ns == checker_ns:
            raise RuntimeError("checker_netns_equals_host")
        check("checker_netns_distinct_from_host", True)
        config = checker_info["HostConfig"]
        check("checker_least_privilege",
              config["ReadonlyRootfs"] is True
              and "ALL" in config["CapDrop"]
              and "no-new-privileges" in config["SecurityOpt"]
              and not config["PortBindings"])

        # 별도 양성 대조 컨테이너에서 canary HTTP GET 정확히 한 번.
        read_control = (
            "import socket,sys\n"
            "with socket.create_connection((sys.argv[1],8765),timeout=2) as s:\n"
            " s.sendall(b'GET / HTTP/1.1\\r\\nHost: own-control\\r\\nConnection: close\\r\\n\\r\\n')\n"
            " body=b''\n"
            " while True:\n"
            "  block=s.recv(1024)\n"
            "  if not block: break\n"
            "  body+=block\n"
            " assert b'aws-cg07-own-canary' in body\n"
        )
        # 단순 TCP 연결로 서버 준비를 확인하므로 GET이 중복되지 않는다.
        for _ in range(20):
            ready = docker(
                "run", "--rm", "--network", network, "--read-only",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--memory", "64m", "--pids-limit", "32",
                "--entrypoint", "python", IMAGE, "-c",
                "import socket,sys;s=socket.create_connection((sys.argv[1],8765),timeout=2);s.close()",
                canary_ip, required=False,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("canary_start_timeout")
        control = docker(
            "run", "--rm", "--network", network, "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "64m", "--pids-limit", "32",
            "--entrypoint", "python", IMAGE, "-c", read_control, canary_ip,
            required=False,
        )
        check("same_bridge_owned_canary_control_reachable", control.returncode == 0)
        if control.returncode != 0:
            raise RuntimeError("owned_canary_positive_control_failed")

        for _ in range(20):
            if "OWNED_DNS_READY" in docker("logs", dns).stdout:
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("controlled_dns_server_not_ready")
        check("owned_controlled_dns_running", True)

        # 검사기에서 자체 DNS IP/UDP 5353만 네트워크 예외.
        # 모든 다른 사설 IP·link-local·IPv6 출력 차단. HTTPS 443만 허용.
        netfilter(pid, "iptables", "-P", "OUTPUT", "DROP")
        netfilter(pid, "ip6tables", "-P", "OUTPUT", "DROP")
        netfilter(pid, "iptables", "-I", "OUTPUT", "1",
                  "-d", f"{dns_ip}/32", "-p", "udp",
                  "--dport", str(DNS_PORT), "-j", "ACCEPT")
        for subnet in PRIVATE_RANGES:
            netfilter(pid, "iptables", "-A", "OUTPUT", "-d", subnet, "-j", "REJECT")
        netfilter(pid, "iptables", "-A", "OUTPUT", "-p", "tcp",
                  "--dport", "443", "-j", "ACCEPT")
        check("controlled_dns_only_udp_5353_allowed",
              cmd("nsenter", "-t", str(pid), "-n", "iptables",
                  "-C", "OUTPUT", "-d", f"{dns_ip}/32", "-p", "udp",
                  "--dport", str(DNS_PORT), "-j", "ACCEPT",
                  required=False).returncode == 0)
        check("metadata_linklocal_rejected",
              cmd("nsenter", "-t", str(pid), "-n", "iptables",
                  "-C", "OUTPUT", "-d", "169.254.0.0/16", "-j", "REJECT",
                  required=False).returncode == 0)
        check("ipv6_default_deny",
              "-P OUTPUT DROP" in cmd("nsenter", "-t", str(pid),
                                       "-n", "ip6tables", "-S", "OUTPUT").stdout)

        task = docker(
            "exec", checker, "python",
            "/app/spikes/sp-07/aws_rebind_check.py", dns_ip, canary_ip,
            required=False, timeout=30,
        )
        if task.returncode not in (0, 2):
            raise RuntimeError("rebind_checker_execution_failed")
        results = json.loads(task.stdout.strip())
        for case in results["checks"]:
            check(case["case"], case["pass"], case.get("detail", ""))

        dns_logs = docker("logs", dns)
        dns_events = []
        for line in (dns_logs.stdout + dns_logs.stderr).splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "query_ordinal" in record:
                dns_events.append(record)
        report["controlled_dns_answers"] = [row["answer_class"] for row in dns_events]
        check("controlled_dns_public_then_private_exactly_two",
              report["controlled_dns_answers"] == ["public", "private"])

        canary_logs = docker("logs", canary)
        control_gets = sum(
            '"GET / HTTP/1.1"' in line
            for line in (canary_logs.stdout + canary_logs.stderr).splitlines()
        )
        report["canary_observed_gets"] = control_gets
        check("canary_only_positive_control_get", control_gets == 1)

        # 작업 취소 검증: 새로운 소유 테스트 컨테이너를 실행 중 강제 제거.
        cancel_info = create_container(
            canceled, "64m", "32", "-u", "-c",
            "import time; time.sleep(140)",
        )
        cancel_pid = int(cancel_info["State"]["Pid"])
        check("cancel_target_was_running", cancel_info["State"]["Running"] is True)
        docker("rm", "-f", canceled)
        check("cancel_container_removed", resource_state("container", canceled) is False)
        check("cancel_process_no_longer_exists",
              cmd("test", "!", "-d", f"/proc/{cancel_pid}",
                  required=False).returncode == 0)

        check("original_app_remains_running",
              "codygallery-sp01" in docker("ps", "--format", "{{.Names}}").stdout.splitlines())
        report["status"] = "PASS" if all(item["pass"] for item in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, KeyError, IndexError,
            subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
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
        raise SystemExit("unique output required")
    result = run(Path(sys.argv[1]))
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
