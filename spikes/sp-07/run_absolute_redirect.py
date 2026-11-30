"""소유 Cloudflare preview만 이용한 Docker 실제 절대 302 사설 DNS 차단 검증.

호스트 방화벽과 기존 Docker·AWS·Cloudflare 운영 배포는 변경하지 않는다.
실험용 Cloudflare preview는 별도 관리하며 이 실행기에서는 생성/삭제하지 않는다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from run_local_canary import IMAGE, docker, resource_state


CANARY_CODE = (
    "from http.server import BaseHTTPRequestHandler,HTTPServer\n"
    "class H(BaseHTTPRequestHandler):\n"
    " def do_GET(self):\n"
    "  body=b'owned-private-canary'\n"
    "  self.send_response(200)\n"
    "  self.send_header('Content-Length',str(len(body)))\n"
    "  self.end_headers()\n"
    "  self.wfile.write(body)\n"
    "HTTPServer(('0.0.0.0',8765),H).serve_forever()\n"
)


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:10]
    network = f"cg-sp07-abs-net-{suffix}"
    canary = f"cg-sp07-abs-canary-{suffix}"
    created: list[tuple[str, str]] = []
    checks: list[dict] = []
    report: dict = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "development PC Docker, owned Cloudflare preview and disposable same-bridge canary",
        "status": "IN_PROGRESS", "checks": checks,
    }

    def check(case: str, ok: bool) -> None:
        checks.append({"case": case, "pass": bool(ok)})

    def must(*args: str) -> str:
        result = docker(*args)
        if result.returncode != 0:
            raise RuntimeError("docker_" + args[0] + "_failed")
        return result.stdout.strip()

    try:
        must("image", "inspect", IMAGE)
        for kind, name in (("network", network), ("container", canary)):
            if resource_state(kind, name) is not False:
                raise RuntimeError("resource_name_collision_or_unknown")
        created.append(("network", network))
        must("network", "create", "--driver", "bridge", network)
        created.append(("container", canary))
        must(
            "run", "-d", "--name", canary, "--network", network, "--restart", "no",
            "--user", "10001:10001", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--memory", "96m",
            "--pids-limit", "32", "--entrypoint", "python", IMAGE,
            "-u", "-c", CANARY_CODE,
        )
        info = json.loads(must("container", "inspect", canary))[0]
        config = info["HostConfig"]
        check("canary_nonroot_readonly_no_host_ports",
              info["Config"]["User"] == "10001:10001"
              and config["ReadonlyRootfs"] and "ALL" in config["CapDrop"]
              and "no-new-privileges" in config["SecurityOpt"]
              and not config["PortBindings"] and not info["Mounts"])
        ip = info["NetworkSettings"]["Networks"][network]["IPAddress"]
        root = Path(__file__).resolve().parent
        normalize = root.parent / "sp-06" / "normalize_url.py"
        expected = root.parent / "sp-04" / "fixtures" / "v2" / "gallery" / "index.html"
        mounts = [
            "--mount", f"type=bind,source={root / 'guarded_http.py'},target=/app/spikes/sp-07/guarded_http.py,readonly",
            "--mount", f"type=bind,source={root / 'check_absolute_redirect.py'},target=/app/spikes/sp-07/check_absolute_redirect.py,readonly",
            "--mount", f"type=bind,source={normalize},target=/app/spikes/sp-06/normalize_url.py,readonly",
            "--mount", f"type=bind,source={expected},target=/app/fixture/v2/index.html,readonly",
        ]
        checker = []
        for _ in range(15):
            result = docker(
                "run", "--rm", "--network", network, "--user", "10001:10001",
                "--read-only", "--cap-drop", "ALL", "--security-opt",
                "no-new-privileges", "--memory", "128m", "--pids-limit", "64",
                *mounts, "--entrypoint", "python", IMAGE,
                "/app/spikes/sp-07/check_absolute_redirect.py", ip,
                timeout=38,
            )
            if result.returncode in (0, 2) and result.stdout.strip():
                report["checker_exit_code"] = result.returncode
                checked = json.loads(result.stdout.strip())
                checker = checked["checks"]
                for entry in checker:
                    check(entry["case"], entry["pass"])
                report["safe_public_hops"] = checked["safe_public_hops"]
                report["rebinding_first_hops"] = checked["rebinding_first_hops"]
                break
            # 일회용 canary가 준비되기 전 소켓 연결 오류에만 짧게 재시도한다.
            time.sleep(0.2)
        if not checker:
            raise RuntimeError("checker_failed_before_json")

        log = docker("logs", canary)
        if log.returncode != 0:
            raise RuntimeError("canary_logs_failed")
        count = sum('"GET / HTTP/1.1" 200' in line for line in
                    (log.stdout + log.stderr).splitlines())
        report["canary_observed_gets"] = count
        check("canary_control_only_one_get", count == 1)
        report["status"] = "PASS" if all(item["pass"] for item in checks) else "FAIL"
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
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("unique result path required")
    result = run(Path(sys.argv[1]))
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
