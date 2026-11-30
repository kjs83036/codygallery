"""로그인된 Tailscale에서 합성 Funnel HTTPS를 짧게 시험하고 정리한다.

기존 Serve/Funnel 설정이 없는 장치에서만 실행하며 실제 계정 URL·토큰을 기록하지 않는다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import time

from funnel_preflight import validate_public_host


TAILSCALE = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tailscale" / "tailscale.exe"
PROBE = Path(__file__).with_name("funnel_preflight.py")
PORT = 18889


def cli(*args: str, timeout: float = 12) -> subprocess.CompletedProcess:
    return subprocess.run([str(TAILSCALE), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def cli_json(*args: str) -> dict:
    proc = cli(*args)
    if proc.returncode != 0:
        raise RuntimeError("tailscale_" + args[0] + "_status_failed")
    obj = json.loads(proc.stdout)
    if not isinstance(obj, dict):
        raise RuntimeError("unexpected_cli_json")
    return obj


def http_check(host: str, method: str, path: str, token: str | None) -> tuple[int, bool]:
    conn = http.client.HTTPSConnection(host, 443,
        context=ssl.create_default_context(), timeout=10)
    try:
        headers = {"Cache-Control": "no-cache"}
        if token is not None:
            headers["X-Spike-Probe-Token"] = token
        conn.request(method, path, headers=headers)
        resp = conn.getresponse()
        body = resp.read(32769)
        marker_ok = (resp.getheader("X-Spike") == "codygallery-sp01"
                     and len(body) <= 32768)
        status = resp.status
        return status, bool(marker_ok)
    finally:
        conn.close()


def local_ready(token: str, timeout: float = 15) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=2)
            conn.request("GET", "/healthz/", headers={"X-Spike-Probe-Token": token})
            resp = conn.getresponse()
            ok = resp.status == 200 and resp.getheader("X-Spike") == "codygallery-sp01"
            resp.read()
            conn.close()
            if ok:
                return True
        except OSError:
            pass
        time.sleep(0.3)
    return False


def stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    if os.getenv("DATABASE_URL") or os.getenv("SP01_ENV"):
        raise RuntimeError("real_db_environment_disallowed")
    state = cli_json("status", "--json")
    if state.get("BackendState") != "Running" or not state.get("Self", {}).get("Online"):
        raise RuntimeError("tailscale_not_connected")
    host = validate_public_host(state["Self"]["DNSName"].rstrip("."))
    if cli_json("funnel", "status", "--json") or cli_json("serve", "status", "--json"):
        raise RuntimeError("preexisting_serve_or_funnel_configuration")
    with socket.socket() as s:
        s.bind(("127.0.0.1", PORT))

    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "synthetic Django, loopback, two GET endpoints; public HTTPS short-lived",
        "connected_tailnet": True, "existing_funnel_or_serve": False,
        "hostname_saved": False, "token_saved": False,
        "checks": [], "status": "IN_PROGRESS",
    }
    token = secrets.token_urlsafe(40)
    env = os.environ.copy()
    env["SP01_FUNNEL_TOKEN"] = token
    local_proc = None
    funnel_proc = None
    configured = False
    try:
        local_proc = subprocess.Popen([sys.executable, "-u", str(PROBE), "--mode", "serve",
            "--port", str(PORT), "--public-host", host, "--duration", "240"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=env)
        if not local_ready(token):
            raise RuntimeError("synthetic_local_listener_not_ready")
        report["checks"].append({"case": "local_ready", "pass": True})

        # 포그라운드 Funnel: 실험 프로세스 종료 시 공개 경로도 닫히도록 한다.
        funnel_proc = subprocess.Popen([str(TAILSCALE), "funnel", "--yes", str(PORT)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(40):
            if cli_json("funnel", "status", "--json"):
                configured = True
                break
            if funnel_proc.poll() is not None:
                output_text = funnel_proc.communicate(timeout=3)[0].decode("utf-8", "replace").lower()
                if "administrator" in output_text or "permission" in output_text:
                    raise RuntimeError("funnel_requires_windows_admin")
                if "enable" in output_text or "access" in output_text:
                    raise RuntimeError("funnel_requires_tailnet_enablement")
                raise RuntimeError("funnel_cli_exited_early")
            time.sleep(0.5)
        if not configured:
            stop(funnel_proc)
            # CLI가 브라우저 승인 대기 중일 수 있다. 계정 URL을 공개하지 않고 분류만 저장한다.
            hint = (funnel_proc.communicate(timeout=3)[0] or b"").decode("utf-8", "replace").lower()
            if "administrator" in hint or "elevat" in hint or "permission denied" in hint:
                raise RuntimeError("funnel_requires_windows_admin")
            if "enable" in hint or "visit" in hint or "authorize" in hint or "approve" in hint:
                raise RuntimeError("funnel_requires_tailnet_enablement")
            if "error" in hint or "failed" in hint:
                raise RuntimeError("funnel_cli_error_without_config")
            raise RuntimeError("funnel_configuration_timeout")
        report["checks"].append({"case": "funnel_configured", "pass": True})

        # 인증서를 OS 신뢰 저장소/호스트명 검증 없이 우회하지 않는다.
        deadline = time.monotonic() + 70
        for _ in range(14):
            try:
                status, marked = http_check(host, "GET", "/healthz/", token)
                if status == 200 and marked:
                    break
            except (OSError, ssl.SSLError):
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError("https_public_probe_timeout")
            time.sleep(4)
        else:
            raise RuntimeError("https_public_probe_failed")
        report["checks"].append({"case": "tls_verified_health", "pass": True})
        for name, method, path, tok, expected in (
            ("anonymous", "GET", "/healthz/", None, 403),
            ("wrong_token", "GET", "/healthz/", "bad", 403),
            ("probe", "GET", "/probe/", token, 200),
            ("unknown_route", "GET", "/admin/", token, 404),
            ("method_denied", "POST", "/healthz/", token, 405),
        ):
            code, marker_ok = http_check(host, method, path, tok)
            passed = code == expected and (expected != 200 or marker_ok)
            report["checks"].append({"case": name, "expected": expected,
                                     "actual": code, "pass": passed})
            if not passed:
                raise RuntimeError("https_access_policy_mismatch")

        # 동일 HTTPS 주소에서 합성 앱 프로세스 교체 후 복귀 확인.
        stop(local_proc)
        local_proc = subprocess.Popen([sys.executable, "-u", str(PROBE), "--mode", "serve",
            "--port", str(PORT), "--public-host", host, "--duration", "120"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=env)
        if not local_ready(token):
            raise RuntimeError("local_restarted_listener_not_ready")
        code, marker_ok = http_check(host, "GET", "/healthz/", token)
        resumed = code == 200 and marker_ok
        report["checks"].append({"case": "same_url_after_local_restart", "pass": resumed})
        if not resumed:
            raise RuntimeError("https_after_restart_failed")
        report["status"] = "PASS"
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        report["status"] = "BLOCKED" if "requires" in str(exc) else "FAIL"
        report["failure_code"] = str(exc).splitlines()[0][:80]
    finally:
        stop(funnel_proc)
        if configured or cli_json("funnel", "status", "--json"):
            reset_result = cli("funnel", "reset", timeout=15)
            report["funnel_reset_ok"] = reset_result.returncode == 0
        else:
            report["funnel_reset_ok"] = True
        stop(local_proc)
        report["funnel_config_empty_after"] = not bool(cli_json("funnel", "status", "--json"))
        report["serve_config_empty_after"] = not bool(cli_json("serve", "status", "--json"))
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", PORT))
                report["loopback_listener_closed"] = True
            except OSError:
                report["loopback_listener_closed"] = False
        if not all(report.get(k, False) for k in (
                "funnel_reset_ok", "funnel_config_empty_after",
                "serve_config_empty_after", "loopback_listener_closed")):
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
                          "failure_code": result.get("failure_code"),
                          "cleanup_confirmed": all(result.get(k, False) for k in (
                              "funnel_reset_ok", "funnel_config_empty_after",
                              "serve_config_empty_after", "loopback_listener_closed"))}, ensure_ascii=False))
        raise SystemExit(0 if result["status"] == "PASS" else 2)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"BLOCKED: {type(exc).__name__}")
        raise SystemExit(2) from None
