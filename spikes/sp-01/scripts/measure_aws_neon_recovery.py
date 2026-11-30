"""격리 Neon의 자연 절전 복귀와 자기 세션 종료 이후 재연결을 측정한다.

원격 DB URI는 일회용 클립보드에서 가져와 SSH 표준 입력으로만 전달한다.
DB 스키마나 외부 세션에 변화를 주지 않고, 본인 세션만 종료한다.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

from measure_aws_neon_tls import clear_clipboard, read_clipboard, validate_url


REMOTE_SOURCE = r'''
import json
import sys
from datetime import datetime, timezone
from time import perf_counter, sleep

import psycopg

URL = __NEON_URI__
CA = "/etc/ssl/certs/ca-certificates.crt"
samples = []
KILLED_PID = None


def utc():
    return datetime.now(timezone.utc).isoformat()


def connect():
    return psycopg.connect(URL, sslmode="verify-full", sslrootcert=CA,
                           connect_timeout=20, autocommit=True)


def check(conn):
    if not conn.pgconn.ssl_in_use:
        raise RuntimeError("tls_absent")
    with conn.cursor() as cur:
        cur.execute("SELECT 1, pg_backend_pid(), current_database()")
        one, pid, database = cur.fetchone()
        if one != 1 or database != "sp01_tls_probe":
            raise RuntimeError("database_mismatch")
        return pid


def sample(phase, attempt, action):
    at = utc()
    start = perf_counter()
    outcome = action()
    samples.append({"phase": phase, "attempt": attempt, "started_at_utc": at,
                    "duration_ms": round((perf_counter() - start) * 1000, 3),
                    "outcome": outcome})


def first_connect():
    with connect() as conn:
        check(conn)
    return "PASS"


def kill_only_own_session():
    global KILLED_PID
    conn = connect()
    try:
        KILLED_PID = check(conn)
        try:
            with conn.cursor() as cur:
                # The target PID always belongs to this exact connection.
                cur.execute("SELECT pg_terminate_backend(pg_backend_pid())")
                cur.fetchone()
        except psycopg.OperationalError:
            # Neon/Postgres closes the very connection executing the query.
            if not conn.closed:
                raise RuntimeError("termination_was_not_observed")
            return "EXPECTED_DISCONNECT"
        raise RuntimeError("termination_did_not_disconnect")
    finally:
        conn.close()


def reconnect():
    with connect() as conn:
        pid = check(conn)
        if pid == KILLED_PID:
            raise RuntimeError("backend_pid_not_changed")
    return "PASS"


def warm():
    with connect() as conn:
        check(conn)
    return "PASS"


try:
    # No prior SELECT: first connection occurs when compute was observed suspended.
    sample("first_after_suspended", 1, first_connect)
    sample("self_session_termination", 1, kill_only_own_session)
    for attempt in range(1, 6):
        try:
            sample("reconnect_after_termination", attempt, reconnect)
            break
        except psycopg.OperationalError:
            samples.append({"phase": "reconnect_retry", "attempt": attempt,
                            "started_at_utc": utc(), "duration_ms": 0,
                            "outcome": "TRANSIENT_ERROR"})
            sleep(0.25 * attempt)
    else:
        raise RuntimeError("reconnection_retries_exhausted")
    for n in range(1, 11):
        sample("steady_fresh_connection", n, warm)
    print(json.dumps({"samples": samples, "verified_tls": True,
                      "target_db": "sp01_tls_probe", "self_termination": True}))
except Exception as exc:
    # Never include the exception message: psycopg can embed connection URIs.
    print(json.dumps({"error_type": type(exc).__name__,
                      "last_phase": samples[-1]["phase"] if samples else "first",
                      "completed_samples": len(samples)}), file=sys.stderr)
    sys.exit(2)
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", args.host) or args.host.startswith("-"):
        raise ValueError("invalid_host")
    if not args.key_file.is_file() or args.output.exists():
        raise ValueError("key_missing_or_output_exists")

    url = read_clipboard()
    try:
        validate_url(url)
    finally:
        clear_clipboard()
    remote_program = REMOTE_SOURCE.replace("__NEON_URI__", repr(url))
    del url
    command = [
        "ssh", "-T", "-i", str(args.key_file), "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
        f"ec2-user@{args.host}", "sudo -n docker exec -i codygallery-sp01 python -",
    ]
    process = subprocess.run(command, input=remote_program, capture_output=True,
                             text=True, encoding="utf-8", timeout=180)
    if process.returncode:
        # Raw stderr may contain credentials; only parse a known JSON object.
        safe = {}
        try:
            safe = json.loads(process.stderr.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            pass
        error = safe.get("error_type") if safe.get("error_type") in {
            "OperationalError", "ProgrammingError", "RuntimeError", "InterfaceError"
        } else "RemoteError"
        print(f"BLOCKED: remote_exit={process.returncode}, error_type={error}, "
              f"completed={safe.get('completed_samples', 0)}")
        return 2
    try:
        data = json.loads(process.stdout.strip())
        samples = data["samples"]
    except (KeyError, TypeError, ValueError):
        print("FAIL: unexpected_remote_result")
        return 2
    phases = [s["phase"] for s in samples]
    if (not data.get("verified_tls") or not data.get("self_termination")
            or phases.count("first_after_suspended") != 1
            or phases.count("self_session_termination") != 1
            or phases.count("reconnect_after_termination") != 1
            or phases.count("steady_fresh_connection") != 10
            or any(s["outcome"] not in {"PASS", "EXPECTED_DISCONNECT", "TRANSIENT_ERROR"} for s in samples)):
        print("FAIL: incomplete_recovery_evidence")
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["phase", "attempt", "started_at_utc",
                                                 "duration_ms", "outcome"])
        writer.writeheader()
        writer.writerows(samples)
    for label in ["first_after_suspended", "self_session_termination", "reconnect_after_termination"]:
        row = next(s for s in samples if s["phase"] == label)
        print(f"{label}: {row['outcome']}, {row['duration_ms']}ms, attempt={row['attempt']}")
    print("TLS=PASS; isolated_db=PASS; stable=10/10; no_schema_changes=true")
    print(f"OUTPUT={args.output}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"BLOCKED: {type(exc).__name__}")
        sys.exit(2)
