"""SP-07: 실제로 도달 가능한 본인 소유 사설 canary를 DNS/IP 차단기가 거부하는지 실증."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

from run_local_canary import IMAGE, SERVER_CODE, docker, resource_state


CHECK_CODE = (
    "import json,socket,sys,urllib.request\n"
    "sys.path.insert(0,'/app/spikes/sp-07')\n"
    "from guarded_http import guarded_fetch,GuardError,HopResponse\n"
    "ip=sys.argv[1]\n"
    "result={'control_reachable':False,'private_dns_blocked':False,"
    "'mixed_dns_blocked':False,'rebind_redirect_blocked':False,'guarded_connections':0}\n"
    "opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))\n"
    "try:\n"
    " with opener.open('http://'+ip+':8765/',timeout=3) as response:\n"
    "  result['control_reachable']=(response.status==200 and response.read(100)==b'sp07-own-fixture')\n"
    "except Exception:\n"
    " pass\n"
    "def denied_request(*args):\n"
    " result['guarded_connections']+=1\n"
    " raise RuntimeError('unexpected_private_connection_attempt')\n"
    "def private_dns(host,port): return [(socket.AF_INET,ip)]\n"
    "def mixed_dns(host,port): return [(socket.AF_INET,'1.1.1.1'),(socket.AF_INET,ip)]\n"
    "for name,resolver in [('private_dns_blocked',private_dns),('mixed_dns_blocked',mixed_dns)]:\n"
    " try:\n"
    "  guarded_fetch('http://canary.example.invalid/',resolve=resolver,request=denied_request)\n"
    " except GuardError as exc:\n"
    "  result[name]=(str(exc)=='dns_non_global')\n"
    "seen=[0]\n"
    "def changed_dns(host,port):\n"
    " seen[0]+=1\n"
    " return [(socket.AF_INET,'1.1.1.1' if seen[0]==1 else ip)]\n"
    "calls=[0]\n"
    "def fake_redirect(*args):\n"
    " calls[0]+=1\n"
    " return HopResponse(302,{'location':'/second'},b'')\n"
    "try:\n"
    " guarded_fetch('http://canary.example.invalid/',resolve=changed_dns,request=fake_redirect)\n"
    "except GuardError as exc:\n"
    " result['rebind_redirect_blocked']=(str(exc)=='dns_non_global' and calls[0]==1)\n"
    "print(json.dumps(result))\n"
)


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:12]
    network = f"cg-sp07-gate-net-{suffix}"
    server = f"cg-sp07-gate-canary-{suffix}"
    created: list[tuple[str, str]] = []
    checks = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "disposable same-bridge canary; genuine private control, guarded fake DNS",
        "checks": checks,
        "status": "IN_PROGRESS",
    }

    def check(case: str, passed: bool) -> None:
        checks.append({"case": case, "pass": bool(passed)})

    def must(*args: str, timeout: int = 25) -> str:
        result = docker(*args, timeout=timeout)
        if result.returncode:
            raise RuntimeError("docker_" + args[0] + "_failed")
        return result.stdout.strip()

    try:
        must("image", "inspect", IMAGE)
        for kind, name in (("network", network), ("container", server)):
            if resource_state(kind, name) is not False:
                raise RuntimeError("existing_or_unknown_resource")
        created.append(("network", network))
        must("network", "create", "--driver", "bridge", network)
        created.append(("container", server))
        must("run", "-d", "--name", server, "--network", network,
             "--read-only", "--cap-drop", "ALL",
             "--security-opt", "no-new-privileges", "--memory", "128m",
             "--pids-limit", "64", IMAGE, "python", "-u", "-c", SERVER_CODE)
        inspect = json.loads(must("container", "inspect", server))[0]
        ip = inspect["NetworkSettings"]["Networks"][network]["IPAddress"]
        config = inspect["HostConfig"]
        check("canary_no_host_ports_and_least_privilege",
              not config["PortBindings"] and config["ReadonlyRootfs"]
              and "ALL" in config["CapDrop"]
              and "no-new-privileges" in config["SecurityOpt"])
        root = Path(__file__).resolve().parent
        normalize = root.parent / "sp-06" / "normalize_url.py"
        mounts = [
            "--mount", f"type=bind,source={root / 'guarded_http.py'},target=/app/spikes/sp-07/guarded_http.py,readonly",
            "--mount", f"type=bind,source={normalize},target=/app/spikes/sp-06/normalize_url.py,readonly",
        ]
        for _ in range(20):
            command = docker(
                "run", "--rm", "--network", network,
                "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "--memory", "128m", "--pids-limit", "64",
                *mounts, IMAGE, "python", "-c", CHECK_CODE, ip,
                timeout=25,
            )
            if command.returncode == 0:
                observed = json.loads(command.stdout)
                if observed["control_reachable"]:
                    break
            time.sleep(0.2)
        else:
            raise RuntimeError("owned_canary_control_unavailable")

        check("own_private_canary_control_reachable", observed["control_reachable"])
        for case in ("private_dns_blocked", "mixed_dns_blocked",
                     "rebind_redirect_blocked"):
            check(case, observed[case])
        check("guard_never_connected_to_private_canary",
              observed["guarded_connections"] == 0)

        logs = ""
        for _ in range(8):
            result = docker("logs", server)
            if result.returncode:
                raise RuntimeError("canary_log_unavailable")
            logs = result.stdout + result.stderr
            if '"GET / HTTP/1.1"' in logs:
                break
            time.sleep(0.2)
        gets = sum('"GET / HTTP/1.1"' in line for line in logs.splitlines())
        report["observed_canary_gets"] = gets
        check("canary_received_control_only", gets == 1)
        report["status"] = "PASS" if all(item["pass"] for item in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, KeyError, IndexError,
            json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:80]
    finally:
        cleanup = []
        for kind, name in reversed(created):
            if resource_state(kind, name) is True:
                docker("rm", "-f", name) if kind == "container" else docker("network", "rm", name)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    result = run(arguments.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
