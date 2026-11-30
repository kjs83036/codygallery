"""SP-05 가짜 OAuth의 로컬 TLS·Edge 브라우저 세션 검증.

실제 Discord 호출과 외부 호스트 접속 없이 127.0.0.1에서만 실행한다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server
from socketserver import ThreadingMixIn

from playwright.sync_api import sync_playwright


class LocalTlsHandler(WSGIRequestHandler):
    def get_environ(self):
        environ = super().get_environ()
        environ["wsgi.url_scheme"] = "https"
        return environ

    def log_message(self, format, *args):
        # 합성 OAuth state조차 콘솔 접근 로그에 남기지 않는다.
        pass


class LocalTlsServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    started_at_utc = datetime.now(timezone.utc).isoformat()

    # Django/가짜 OAuth는 격리 프로세스에서만 로드한다.
    os.environ["DJANGO_SETTINGS_MODULE"] = "origin_probe"
    import django
    from django.conf import settings
    from django.core.wsgi import get_wsgi_application
    import origin_probe

    django.setup()
    settings.ALLOWED_HOSTS = ["localhost"]
    checks: list[dict] = []
    clock = [1000]

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"case": name, "pass": bool(ok), "detail": detail})

    with tempfile.TemporaryDirectory(prefix="sp05-local-tls-") as directory:
        cert, key = Path(directory) / "cert.pem", Path(directory) / "key.pem"
        openssl = Path("C:/Program Files/Git/usr/bin/openssl.exe")
        if not openssl.is_file():
            raise RuntimeError("git_openssl_unavailable")
        process = subprocess.run(
            [str(openssl), "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(key), "-out", str(cert), "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
            capture_output=True, text=True, timeout=15,
        )
        if process.returncode:
            raise RuntimeError("temporary_tls_certificate_failed")

        django_app = get_wsgi_application()

        def tls_wsgi_app(environ, start_response):
            environ["wsgi.url_scheme"] = "https"
            return django_app(environ, start_response)

        server = make_server(
            "127.0.0.1", 0, tls_wsgi_app,
            server_class=LocalTlsServer, handler_class=LocalTlsHandler,
        )
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(certfile=str(cert), keyfile=str(key))
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"https://localhost:{server.server_port}"
        try:
            with patch.object(origin_probe, "now_seconds", side_effect=lambda: clock[0]):
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel="msedge", headless=True)
                    try:
                        context = browser.new_context(ignore_https_errors=True)
                        page = context.new_page()
                        api = context.request

                        invalid = api.get(base + "/auth/start/?return_to=https://evil.invalid/",
                                          max_redirects=0)
                        check("unsafe_return_rejected", invalid.status == 400)

                        start = api.get(base + "/auth/start/", max_redirects=0)
                        params = parse_qs(urlsplit(start.headers.get("location", "")).query)
                        state = params.get("state", [""])[0]
                        check("oauth_start_http", start.status == 302 and bool(state))
                        check("oauth_scope_minimal", params.get("scope") == ["identify"])
                        denied = api.get(base + "/auth/callback/?state=wrong&code=synthetic-code-only",
                                         max_redirects=0)
                        check("oauth_wrong_state_rejected", denied.status == 400)

                        callback = api.get(
                            base + "/auth/callback/?state=" + state + "&code=synthetic-code-only",
                            max_redirects=0,
                        )
                        check("oauth_state_callback", callback.status == 302)
                        check("oauth_replay_rejected", api.get(
                            base + "/auth/callback/?state=" + state + "&code=synthetic-code-only",
                            max_redirects=0).status == 400)
                        check("browser_manage_authenticated",
                              page.goto(base + "/manage/").status == 200)

                        token_response = api.get(base + "/csrf/")
                        token = token_response.text()
                        cookies = {cookie["name"]: cookie for cookie in context.cookies(base)}
                        session = cookies.get("sp05_session", {})
                        csrf_cookie = cookies.get("csrftoken", {})
                        check("session_cookie_secure_httponly_lax",
                              session.get("secure") is True
                              and session.get("httpOnly") is True
                              and session.get("sameSite") == "Lax"
                              and session.get("expires") == -1)
                        check("csrf_cookie_secure_httponly_lax",
                              csrf_cookie.get("secure") is True
                              and csrf_cookie.get("httpOnly") is True
                              and csrf_cookie.get("sameSite") == "Lax")
                        check("browser_js_cookie_inaccessible",
                              "sp05_session" not in page.evaluate("document.cookie")
                              and "csrftoken" not in page.evaluate("document.cookie"))
                        check("csrf_token_issued", token_response.status == 200 and bool(token))

                        cross = api.post(base + "/manage/save/", headers={
                            "Origin": "https://gallery.pages.dev", "X-CSRFToken": token,
                        })
                        check("cross_origin_post_rejected",
                              cross.status == 403
                              and "access-control-allow-origin" not in cross.headers)
                        no_csrf = api.post(base + "/manage/save/", headers={"Origin": base})
                        check("missing_csrf_rejected", no_csrf.status == 403)
                        allowed = api.post(base + "/manage/save/", headers={
                            "Origin": base, "X-CSRFToken": token,
                        })
                        check("same_origin_csrf_post_accepted", allowed.status == 200)

                        # 활동 후 경계는 마지막 정상 POST 기준 1799/1800초.
                        clock[0] = 2799
                        check("idle_29_59_allowed", page.goto(base + "/heartbeat/").status == 200)
                        clock[0] = 2800
                        check("idle_30_00_rejected", api.get(base + "/manage/").status == 401)
                        context.close()

                        fresh = browser.new_context(ignore_https_errors=True)
                        try:
                            check("new_browser_context_no_login",
                                  fresh.request.get(base + "/manage/").status == 401)
                        finally:
                            fresh.close()

                        # 두 번째 세션에서 로그아웃 무효화 확인.
                        clock[0] = 3000
                        other = browser.new_context(ignore_https_errors=True)
                        try:
                            st = other.request.get(base + "/auth/start/", max_redirects=0)
                            next_state = parse_qs(urlsplit(st.headers["location"]).query)["state"][0]
                            other.request.get(base + "/auth/callback/?state=" + next_state
                                              + "&code=synthetic-code-only", max_redirects=0)
                            csrf_response = other.request.get(base + "/csrf/")
                            logged_out = other.request.post(base + "/logout/", headers={
                                "Origin": base, "X-CSRFToken": csrf_response.text(),
                            })
                            check("logout_invalidates_session",
                                  logged_out.status == 204
                                  and other.request.get(base + "/manage/").status == 401)
                        finally:
                            other.close()
                    finally:
                        browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    result = {
        "started_at_utc": started_at_utc,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "environment": "local HTTPS self-signed certificate; Edge headless",
        "scope": "synthetic Discord OAuth only; single process; no real provider",
        "checks": checks,
        "total": len(checks),
        "passed": sum(item["pass"] for item in checks),
        "status": "PASS" if all(item["pass"] for item in checks) else "FAIL",
        "local_https_listener_closed": not thread.is_alive(),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({key: result[key] for key in (
        "status", "total", "passed", "local_https_listener_closed"
    )}, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
