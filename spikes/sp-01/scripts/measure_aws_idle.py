"""기존 AWS SSH 전용 합성 API의 관찰된 장시간 유휴 첫 호출과 warm 30회를 측정한다."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import http.client
import math
from pathlib import Path
import socket
import statistics
import subprocess
import time


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--last-known-http-utc", required=True)
    parser.add_argument("--min-idle-minutes", type=float, default=30)
    parser.add_argument("--local-port", type=int, default=18770)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def request_once(port: int, index: int) -> dict[str, object]:
    started_at_utc = datetime.now(timezone.utc).isoformat()
    start = time.perf_counter()
    status = None
    outcome = "transport_error"
    server_utc = ""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        conn.request("GET", "/healthz/", headers={"Cache-Control": "no-cache"})
        response = conn.getresponse()
        body = response.read()
        status = response.status
        server_utc = response.getheader("X-Spike-Server-UTC", "")
        outcome = ("PASS" if response.status == 200 and b'"ok"' in body
                   and response.getheader("X-Spike") == "codygallery-sp01" else "FAIL")
    except (OSError, http.client.HTTPException):
        outcome = "transport_error"
    finally:
        conn.close()
    return {
        "started_at_utc": started_at_utc,
        "condition": "idle_first" if index == 0 else "warm",
        "sample": index + 1 if index == 0 else index,
        "http_status": status,
        "duration_ms": round((time.perf_counter() - start) * 1000, 3),
        "outcome": outcome,
        "server_utc": server_utc,
    }


def main() -> int:
    args = parse_args()
    if not args.key_file.is_file() or not 1025 <= args.local_port <= 65535:
        raise ValueError("invalid_key_or_port")
    last_http = datetime.fromisoformat(args.last_known_http_utc.replace("Z", "+00:00"))
    if last_http.tzinfo is None:
        raise ValueError("last_request_timestamp_requires_timezone")
    known_gap = (datetime.now(timezone.utc) - last_http).total_seconds()
    if known_gap < args.min_idle_minutes * 60:
        print(f"BLOCKED: observed_gap_minutes={known_gap / 60:.1f}, minimum={args.min_idle_minutes}")
        return 3

    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", args.local_port)) == 0:
            raise RuntimeError("local_port_occupied")

    command = [
        "ssh", "-N", "-T", "-i", str(args.key_file), "-o", "BatchMode=yes",
        "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=10",
        "-o", "StrictHostKeyChecking=yes",
        "-L", f"127.0.0.1:{args.local_port}:127.0.0.1:8000", f"ec2-user@{args.host}",
    ]
    tunnel = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(2)
        if tunnel.poll() is not None:
            raise RuntimeError("ssh_tunnel_did_not_start")
        samples = [request_once(args.local_port, index) for index in range(31)]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(samples[0].keys()))
            writer.writeheader()
            writer.writerows(samples)
    finally:
        tunnel.terminate()
        try:
            tunnel.wait(timeout=6)
        except subprocess.TimeoutExpired:
            tunnel.kill()
            tunnel.wait(timeout=6)

    warm = sorted(float(r["duration_ms"]) for r in samples[1:])
    all_pass = all(r["outcome"] == "PASS" for r in samples)
    print(f"OBSERVED_GAP_MINUTES={known_gap / 60:.2f}")
    print(f"IDLE_FIRST={samples[0]['duration_ms']}ms, HTTP={samples[0]['http_status']}, {samples[0]['outcome']}")
    print(f"WARM n=30, p50={statistics.median(warm):.3f}ms, p95={warm[math.ceil(0.95 * len(warm)) - 1]:.3f}ms, max={warm[-1]:.3f}ms")
    print(f"OUTPUT={args.output}")
    return 0 if all_pass else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"BLOCKED: {type(error).__name__}: {error}")
        raise SystemExit(2)
