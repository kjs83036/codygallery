"""SP-07 로컬 격리 canary: 소유한 Docker fixture만 요청하며 모든 리소스를 정리한다."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time


IMAGE = "python:3.12-alpine"
PREFIX = "codygallery-sp07-local001"
PUBLIC_NETWORK = PREFIX + "-public"
PRIVATE_NETWORK = PREFIX + "-private"
PUBLIC_SERVER = PREFIX + "-site"
PRIVATE_SERVER = PREFIX + "-canary"
SERVER_CODE = (
    "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
    "class Handler(BaseHTTPRequestHandler):\n"
    " def do_GET(self):\n"
    "  self.send_response(200)\n"
    "  self.end_headers()\n"
    "  self.wfile.write(b'sp07-own-fixture')\n"
    " def do_HEAD(self):\n"
    "  self.send_response(200)\n"
    "  self.end_headers()\n"
    "HTTPServer(('0.0.0.0',8765),Handler).serve_forever()\n"
)
CHECK_CODE = (
    "import json,sys,urllib.request\n"
    "url,method=sys.argv[1:3]\n"
    "try:\n"
    " opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))\n"
    " with opener.open(urllib.request.Request(url,method=method),timeout=2) as r:\n"
    "  outcome={'connected':r.status==200 and (method=='HEAD' or r.read(1024)==b'sp07-own-fixture')}\n"
    "except Exception:\n"
    " outcome={'connected':False}\n"
    "print(json.dumps(outcome))\n"
)


def docker(*args: str, timeout: int = 25) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def resource_state(kind: str, name: str) -> bool | None:
    """존재/확인된 부재/접근 오류를 구분해 정리 확인 오표시를 막는다."""
    try:
        result = docker(kind, "inspect", name)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    detail = (result.stderr + result.stdout).lower()
    if (name.lower() in detail and
            ("no such" in detail or (kind == "network" and "not found" in detail))):
        return False
    return None


def must(*args: str) -> str:
    result = docker(*args)
    if result.returncode != 0:
        raise RuntimeError("docker_" + args[0] + "_failed")
    return result.stdout.strip()


def verify_no_prior_resources() -> None:
    # 이 스크립트가 만들지 않은 동일 이름 리소스는 손대지 않는다.
    for name in (PUBLIC_SERVER, PRIVATE_SERVER):
        if resource_state("container", name) is not False:
            raise RuntimeError("existing_container_prevents_safe_test")
    for name in (PUBLIC_NETWORK, PRIVATE_NETWORK):
        if resource_state("network", name) is not False:
            raise RuntimeError("existing_network_prevents_safe_test")


def start_server(name: str, network: str) -> None:
    must("run", "-d", "--name", name, "--network", network,
         "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
         "--memory", "128m", "--pids-limit", "64",
         IMAGE, "python", "-u", "-c", SERVER_CODE)


def query(network: str, url: str, method: str = "GET") -> bool:
    result = docker("run", "--rm", "--network", network, "--read-only",
                    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                    "--memory", "128m", "--pids-limit", "64", IMAGE,
                    "python", "-c", CHECK_CODE, url, method)
    if result.returncode != 0:
        raise RuntimeError("isolated_checker_failed")
    return bool(json.loads(result.stdout)["connected"])


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output already exists")
    verify_no_prior_resources()
    created_containers: list[str] = []
    created_networks: list[str] = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "image": IMAGE, "condition": "local Docker --internal, owned fixture only",
        "checks": [], "status": "IN_PROGRESS",
    }
    try:
        for network in (PUBLIC_NETWORK, PRIVATE_NETWORK):
            created_networks.append(network)
            must("network", "create", "--internal", "--driver", "bridge", network)
        for name, network in ((PUBLIC_SERVER, PUBLIC_NETWORK),
                              (PRIVATE_SERVER, PRIVATE_NETWORK)):
            created_containers.append(name)
            start_server(name, network)

        info = json.loads(must("container", "inspect", PRIVATE_SERVER))[0]
        private_ip = info["NetworkSettings"]["Networks"][PRIVATE_NETWORK]["IPAddress"]
        for name in (PUBLIC_SERVER, PRIVATE_SERVER):
            config = json.loads(must("container", "inspect", name))[0]["HostConfig"]
            valid = (config["ReadonlyRootfs"] is True and "ALL" in config["CapDrop"]
                     and "no-new-privileges" in config["SecurityOpt"])
            report["checks"].append({"case": name.rsplit("-", 1)[-1] + "_least_privilege", "pass": valid})
            if not valid:
                raise RuntimeError("docker_least_privilege_mismatch")

        # 자체 canary가 살아 있는지 전용 사설망에서 먼저 양성 대조한다.
        canary_url = f"http://{PRIVATE_SERVER}:8765/"
        public_url = f"http://{PUBLIC_SERVER}:8765/"
        deadline = time.monotonic() + 20
        while True:
            # 준비 중에는 HEAD만 사용해 canary GET 양성 대조를 정확히 한 번 남긴다.
            if query(PRIVATE_NETWORK, canary_url, "HEAD") and query(PUBLIC_NETWORK, public_url, "HEAD"):
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("owned_fixture_unavailable")
            time.sleep(0.3)
        canary_ready = query(PRIVATE_NETWORK, canary_url)
        report["checks"].append({"case": "canary_reachable_on_own_network", "pass": canary_ready})
        if not canary_ready:
            raise RuntimeError("own_canary_get_failed")

        for i in range(5):
            public_ok = query(PUBLIC_NETWORK, public_url)
            private_blocked = not query(PUBLIC_NETWORK, f"http://{private_ip}:8765/")
            private_still_alive = query(PRIVATE_NETWORK, canary_url, "HEAD")
            report["checks"].append({"case": f"public_fixture_{i+1}", "pass": public_ok})
            report["checks"].append({"case": f"private_canary_blocked_{i+1}", "pass": private_blocked})
            report["checks"].append({"case": f"private_canary_still_alive_{i+1}", "pass": private_still_alive})

        logs = docker("logs", PRIVATE_SERVER)
        if logs.returncode != 0:
            raise RuntimeError("canary_logs_unavailable")
        log_lines = logs.stdout + logs.stderr
        canary_gets = sum('"GET / HTTP/1.1"' in line for line in log_lines.splitlines())
        # 허용망 양성 대조 1회 외 다른 Docker 망에서 canary에 도달한 요청은 없어야 한다.
        report["canary_expected_gets"] = 1
        report["canary_observed_gets"] = canary_gets
        report["checks"].append({"case": "no_cross_network_canary_requests",
                                 "pass": canary_gets == 1})
        report["status"] = "PASS" if all(c["pass"] for c in report["checks"]) else "FAIL"
    except (RuntimeError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = str(exc).splitlines()[0][:100]
    finally:
        for name in reversed(created_containers):
            if resource_state("container", name) is True:
                docker("rm", "-f", name)
        for name in reversed(created_networks):
            if resource_state("network", name) is True:
                docker("network", "rm", name)
        report["cleanup_confirmed"] = all(
            resource_state("container", name) is False
            for name in created_containers
        ) and all(resource_state("network", name) is False
                  for name in created_networks)
        if not report["cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.output)
        print(json.dumps({"status": result["status"],
                          "checks_passed": sum(bool(c["pass"]) for c in result["checks"]),
                          "checks_total": len(result["checks"]),
                          "cleanup_confirmed": result["cleanup_confirmed"],
                          "failure_code": result.get("failure_code")}, ensure_ascii=False))
        raise SystemExit(0 if result["status"] == "PASS" else 2)
    except (ValueError, RuntimeError) as exc:
        print("BLOCKED: " + type(exc).__name__)
        raise SystemExit(2) from None
