"""Windows 클립보드의 격리 Neon URI를 EC2 합성 컨테이너에 일회성으로 전달해 TLS를 측정한다.

실제 URI는 명령 인수, 파일, 출력, Git 기록에 남기지 않는다. 인증 정보는
SSH 표준 입력으로만 전달하며 수집 직후 클립보드를 비운다.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
from urllib.parse import urlsplit


REMOTE_SOURCE = r'''
import json
import sys
from datetime import datetime, timezone
from time import perf_counter

import psycopg

db_url = __NEON_URI__
samples = []
tls = None


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def check_connection(conn):
    global tls
    with conn.cursor() as cur:
        cur.execute("SELECT 1")
        if cur.fetchone()[0] != 1:
            raise RuntimeError("unexpected_select_result")
        if tls is None:
            # Neon의 연결 프록시 뒤 pg_stat_ssl은 클라이언트 TLS와 다른 구간일 수 있다.
            # libpq가 현재 클라이언트 세션에 사용 중인 암호화를 직접 확인한다.
            if not conn.pgconn.ssl_in_use:
                raise RuntimeError("tls_not_confirmed")
            tls = {"enabled": True, "verification": "verify-full", "root_ca": "system-bundle"}


try:
    for index in range(30):
        at = now_utc()
        start = perf_counter()
        with psycopg.connect(db_url, sslmode="verify-full",
                             sslrootcert="/etc/ssl/certs/ca-certificates.crt",
                             connect_timeout=8) as conn:
            check_connection(conn)
        samples.append({"case": "fresh_tls_connect_and_select", "index": index + 1,
                        "started_at_utc": at, "duration_ms": round((perf_counter() - start) * 1000, 3),
                        "status": "PASS"})

    with psycopg.connect(db_url, sslmode="verify-full",
                         sslrootcert="/etc/ssl/certs/ca-certificates.crt",
                         connect_timeout=8) as conn:
        with conn.cursor() as cur:
            for index in range(30):
                at = now_utc()
                start = perf_counter()
                cur.execute("SELECT 1")
                if cur.fetchone()[0] != 1:
                    raise RuntimeError("unexpected_select_result")
                samples.append({"case": "reused_tls_query", "index": index + 1,
                                "started_at_utc": at,
                                "duration_ms": round((perf_counter() - start) * 1000, 3),
                                "status": "PASS"})
    print(json.dumps({"tls": tls, "samples": samples}, ensure_ascii=False))
except Exception as exc:
    detail = str(exc).lower()
    if "certificate" in detail or "verify" in detail:
        category = "tls_certificate"
    elif "password authentication" in detail or "authentication failed" in detail:
        category = "authentication"
    elif "could not translate" in detail or "name or service" in detail:
        category = "dns"
    elif "timeout" in detail or "timed out" in detail:
        category = "timeout"
    elif "connection refused" in detail:
        category = "network_refused"
    elif "channel binding" in detail:
        category = "channel_binding"
    else:
        category = "other"
    print(json.dumps({"error_type": type(exc).__name__, "error_category": category,
                      "samples_completed": len(samples)}),
          file=sys.stderr)
    sys.exit(2)
'''


def read_clipboard() -> str:
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    return result.stdout.strip()


def clear_clipboard() -> None:
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", "Set-Clipboard -Value '[NEON_URI_CLEARED]'"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )


def validate_url(db_url: str) -> None:
    if len(db_url) > 4096:
        raise ValueError("connection_uri_too_long")
    parsed = urlsplit(db_url)
    if parsed.scheme not in {"postgresql", "postgres"}:
        raise ValueError("unexpected_database_scheme")
    if not parsed.password or not parsed.username:
        raise ValueError("database_credentials_missing")
    if not parsed.hostname or not parsed.hostname.endswith(".neon.tech"):
        raise ValueError("unexpected_database_host")
    if parsed.path != "/sp01_tls_probe":
        raise ValueError("not_isolated_sp01_database")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="승인된 EC2 주소; 결과 파일에는 저장하지 않음")
    parser.add_argument("--key-file", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", args.host) or args.host.startswith("-"):
        raise ValueError("invalid_ssh_host")
    if not args.key_file.is_file():
        raise FileNotFoundError("ssh_key_missing")

    db_url = read_clipboard()
    try:
        validate_url(db_url)
    finally:
        clear_clipboard()

    remote_program = REMOTE_SOURCE.replace("__NEON_URI__", repr(db_url))
    del db_url
    ssh_command = [
        "ssh", "-T", "-i", str(args.key_file), "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
        f"ec2-user@{args.host}",
        "sudo -n docker exec -i codygallery-sp01 python -",
    ]
    process = subprocess.run(
        ssh_command, input=remote_program, capture_output=True, text=True,
        encoding="utf-8", timeout=300,
    )
    if process.returncode != 0:
        # 일부 접속 예외에는 URI가 포함될 수 있으므로 원격 stderr를 출력하지 않는다.
        try:
            safe_error = json.loads(process.stderr.strip().splitlines()[-1])
            error_type = safe_error.get("error_type", "UnknownRemoteError")
            error_category = safe_error.get("error_category", "other")
            completed = int(safe_error.get("samples_completed", 0))
        except (IndexError, TypeError, ValueError, AttributeError):
            error_type, error_category, completed = "UnknownRemoteError", "other", 0
        if error_type not in {"OperationalError", "ProgrammingError", "RuntimeError", "InterfaceError", "ImportError"}:
            safe_candidates = re.findall(r"\b([A-Za-z]+(?:Error|Exception))(?::|\s*$)", process.stderr)
            error_type = safe_candidates[-1] if safe_candidates else "UnknownRemoteError"
            if len(error_type) > 80:
                error_type = "UnknownRemoteError"
        line_numbers = re.findall(r'File "<stdin>", line (\d+)', process.stderr)
        source_line = line_numbers[-1] if line_numbers else "unknown"
        if error_category not in {"tls_certificate", "authentication", "dns", "timeout", "network_refused", "channel_binding", "other"}:
            error_category = "other"
        print(f"BLOCKED: remote_exit={process.returncode}, error_type={error_type}, source_line={source_line}, category={error_category}, samples_completed={completed}")
        return 2

    try:
        payload = json.loads(process.stdout.strip())
        samples = payload["samples"]
        tls = payload["tls"]
    except (KeyError, ValueError, TypeError):
        print("FAIL: malformed_remote_response")
        return 2
    if len(samples) != 60 or not tls.get("enabled") or any(x["status"] != "PASS" for x in samples):
        print("FAIL: incomplete_or_unencrypted_samples")
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["case", "index", "started_at_utc", "duration_ms", "status"]
        )
        writer.writeheader()
        writer.writerows(samples)

    def describe(case: str) -> str:
        ordered = sorted(x["duration_ms"] for x in samples if x["case"] == case)
        return (f"n={len(ordered)}, p50={statistics.median(ordered):.3f}ms, "
                f"p95={ordered[28]:.3f}ms, max={ordered[-1]:.3f}ms")

    print(f"TLS_PASS verification={tls['verification']}, root_ca={tls['root_ca']}")
    for label in ("fresh_tls_connect_and_select", "reused_tls_query"):
        print(f"{label}: {describe(label)}")
    print(f"OUTPUT: {args.output}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, FileNotFoundError, subprocess.SubprocessError) as error:
        print(f"BLOCKED: {type(error).__name__}")
        sys.exit(2)
