import argparse
import csv
import time
from datetime import datetime, timezone
from pathlib import Path
import httpx

def measure(client, url, marker):
    start = time.perf_counter()
    status = headers = None
    timing = ""
    server_utc = ""
    outcome = "error"
    try:
        with client.stream("GET", url, follow_redirects=False) as response:
            headers = (time.perf_counter()-start)*1000
            status = response.status_code
            timing = response.headers.get("Server-Timing", "")
            server_utc = response.headers.get("X-Spike-Server-UTC", "")
            body = response.read()
            outcome = "ok" if (status == 200 and marker.encode() in body
                               and response.headers.get("X-Spike") == "codygallery-sp01") else "invalid_response"
    except httpx.TimeoutException:
        outcome = "timeout"
    except httpx.HTTPError:
        outcome = "transport_error"
    return dict(http_status=status, headers_ms=headers, duration_ms=(time.perf_counter()-start)*1000, outcome=outcome, server_timing=timing, server_utc=server_utc)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("--marker", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--count", type=int, default=30)
    p.add_argument("--interval", type=float, default=0)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.count < 1 or a.interval < 0:
        p.error("invalid count or interval")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open("x", newline="", encoding="utf-8") as f, httpx.Client(timeout=65) as client:
        fields = ["started_at_utc","condition","sample","http_status","headers_ms","duration_ms","outcome","server_timing","server_utc"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for i in range(a.count):
            w.writerow(dict(started_at_utc=datetime.now(timezone.utc).isoformat(), condition=a.label, sample=i+1, **measure(client,a.url,a.marker)))
            f.flush()
            if i+1 < a.count:
                time.sleep(a.interval)

if __name__ == "__main__":
    main()
