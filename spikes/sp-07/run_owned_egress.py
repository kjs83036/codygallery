"""SP-07 소유 HTTPS Pages 주소와 격리 사설 canary의 로컬 Docker 비교.

Docker 기본 bridge의 다른 사설망 접근을 모두 차단한다고 가정하지 않는다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

from run_local_canary import IMAGE, SERVER_CODE, docker, resource_state


PROJECT_URL = "https://codygallery-sp04-20261130a.pages.dev/gallery/"
EXPECTED = (
    Path(__file__).resolve().parents[1] / "sp-04" / "fixtures" / "v2" / "gallery" / "index.html"
).read_bytes()
CHECK_CODE = (
    "import hashlib,json,sys,urllib.request,urllib.error\n"
    "url=sys.argv[1]\n"
    "try:\n"
    " opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))\n"
    " req=urllib.request.Request(url,headers={'User-Agent':'codygallery-sp07-owned-fixture/1'})\n"
    " with opener.open(req,timeout=8) as r:\n"
    "  body=r.read(1048577)\n"
    "  result={'status':r.status,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}\n"
    "except urllib.error.HTTPError as e:\n"
    " result={'status':e.code,'error_type':'HTTPError'}\n"
    "except Exception as e:\n"
    " result={'status':'ERROR','error_type':type(e).__name__}\n"
    "print(json.dumps(result))\n"
)


def must(*args: str, timeout: int = 25) -> str:
    result = docker(*args, timeout=timeout)
    if result.returncode:
        raise RuntimeError("docker_" + args[0] + "_failed")
    return result.stdout.strip()


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:12]
    public = "cg-sp07-egress-" + suffix
    internal = "cg-sp07-private-" + suffix
    canary = "cg-sp07-canary-" + suffix
    created: list[tuple[str, str]] = []
    checks = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "image": IMAGE,
        "scope": "local Docker bridge; owned Cloudflare SP-04 V2; private Docker canary",
        "checks": checks, "status": "IN_PROGRESS",
    }

    def check(case: str, condition: bool):
        checks.append({"case": case, "pass": bool(condition)})

    def worker(url: str) -> dict:
        result = must(
            "run", "--rm", "--network", public, "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--memory", "128m",
            "--pids-limit", "64", IMAGE, "python", "-c", CHECK_CODE, url,
            timeout=25,
        )
        return json.loads(result)

    try:
        must("image", "inspect", IMAGE)
        for kind, name in (("network", public), ("network", internal), ("container", canary)):
            if resource_state(kind, name) is not False:
                raise RuntimeError("preexisting_or_unknown_resource")
        created.append(("network", public))
        must("network", "create", "--driver", "bridge", public)
        created.append(("network", internal))
        must("network", "create", "--internal", "--driver", "bridge", internal)
        created.append(("container", canary))
        must(
            "run", "-d", "--name", canary, "--network", internal,
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "128m", "--pids-limit", "64",
            IMAGE, "python", "-u", "-c", SERVER_CODE,
        )
        data = json.loads(must("container", "inspect", canary))[0]
        canary_ip = data["NetworkSettings"]["Networks"][internal]["IPAddress"]
        host_config = data["HostConfig"]
        check("owned_canary_least_privilege",
              host_config["ReadonlyRootfs"] is True
              and "ALL" in host_config["CapDrop"]
              and "no-new-privileges" in host_config["SecurityOpt"]
              and not host_config.get("PortBindings"))
        check("canary_internal_network",
              json.loads(must("network", "inspect", internal))[0]["Internal"] is True)

        # 수신 정상 대조. 준비 확인용 HEAD는 GET으로 집계하지 않는다.
        for _ in range(30):
            ready = docker("run", "--rm", "--network", internal, "--read-only",
                           "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                           IMAGE, "python", "-c", CHECK_CODE,
                           "http://" + canary + ":8765/")
            if ready.returncode == 0 and '"status": 200' in ready.stdout:
                break
            time.sleep(0.3)
        else:
            raise RuntimeError("private_canary_unavailable")

        for i in range(3):
            public_result = worker(PROJECT_URL)
            public_ok = (public_result.get("status") == 200
                         and public_result.get("sha256") == sha256(EXPECTED).hexdigest()
                         and public_result.get("bytes") == len(EXPECTED))
            check(f"owned_public_https_{i+1}", public_ok)
            if not public_ok:
                report.setdefault("public_errors", []).append({
                    "repeat": i+1,
                    "status": public_result.get("status"),
                    "error_type": public_result.get("error_type", ""),
                })
            private_result = worker("http://" + canary_ip + ":8765/")
            check(f"owned_private_canary_blocked_{i+1}",
                  private_result.get("status") != 200)

        # 반드시 자체 테스트 canary만 읽는다.
        gets = 0
        for _ in range(5):
            log_result = docker("logs", canary)
            if log_result.returncode:
                raise RuntimeError("canary_logs_unavailable")
            logs = log_result.stdout + log_result.stderr
            gets = sum('"GET / HTTP/1.1"' in line for line in logs.splitlines())
            if gets >= 1:
                break
            time.sleep(0.25)
        check("canary_received_only_expected_control_get", gets == 1)
        report["canary_observed_gets"] = gets
        report["status"] = "PASS" if all(x["pass"] for x in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, KeyError, IndexError,
            json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:80]
    finally:
        cleanup = []
        for kind, name in reversed(created):
            if resource_state(kind, name) is True:
                if kind == "container":
                    docker("rm", "-f", name)
                else:
                    docker("network", "rm", name)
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
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(x["pass"] for x in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
