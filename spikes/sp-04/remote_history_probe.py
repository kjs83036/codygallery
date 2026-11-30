"""SP-04: 이미 기록된 합성 Cloudflare Pages 배포 2개의 잔존을 읽기 전용 검증한다.

외부 리소스 변경·로그인·배포 삭제를 하지 않는다. 계정에 소속된 모든 URL을
수집하는 도구가 아니며, 조회한 공개 경로에만 결과를 한정해야 한다.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


FIXTURE_HOSTS = {
    "canonical": "https://codygallery-sp01.pages.dev",
    "previous": "https://9c53abf1.codygallery-sp01.pages.dev",
    "then_current": "https://ef095562.codygallery-sp01.pages.dev",
}
FIXTURE_PATHS = ("/gallery/", "/images/card.svg")
HEADER_KEYS = ("cf-cache-status", "cache-control", "age", "x-robots-tag", "content-type")


def fetch(url: str) -> dict:
    begin = time.monotonic()
    request = Request(url, headers={"User-Agent": "codygallery-sp04-read-only-check/1"})
    try:
        with urlopen(request, timeout=12) as response:
            body = response.read(1024 * 1024 + 1)
            result = {"status": response.status, "headers": {k.lower(): v for k, v in response.headers.items()},
                      "body_size": len(body),
                      "sha256": sha256(body).hexdigest(),
                      "truncated": len(body) > 1024 * 1024}
    except HTTPError as response:
        body = response.read(1024 * 1024 + 1)
        result = {"status": response.code, "headers": {k.lower(): v for k, v in response.headers.items()},
                  "body_size": len(body), "sha256": sha256(body).hexdigest(),
                  "truncated": len(body) > 1024 * 1024}
    except (URLError, OSError, TimeoutError) as exc:
        result = {"status": "ERROR", "headers": {}, "body_size": 0,
                  "sha256": "", "truncated": False,
                  "error_type": type(exc).__name__}
    result["elapsed_ms"] = round((time.monotonic() - begin) * 1000, 2)
    return result


def run(output: Path, *, repeats: int = 5) -> dict:
    if output.exists():
        raise ValueError("output already exists")
    if not (1 <= repeats <= 20):
        raise ValueError("repeats outside controlled range")
    rows = []
    for i in range(repeats):
        for host_role, host in FIXTURE_HOSTS.items():
            for path in FIXTURE_PATHS:
                # queryless 와 고정 cache-miss 후보를 번갈아 측정한다.
                variant = "queryless" if i % 2 == 0 else "query_nonce"
                url = host + path + ("?sp04-readonly=" + str(i) if i % 2 else "")
                result = fetch(url)
                row = {"observed_utc": datetime.now(timezone.utc).isoformat(),
                       "iteration": i + 1, "role": host_role, "path": path,
                       "variant": variant, "status": result["status"],
                       "bytes": result["body_size"], "sha256": result["sha256"],
                       "elapsed_ms": result["elapsed_ms"],
                       "truncated": result["truncated"],
                       "error_type": result.get("error_type", "")}
                for key in HEADER_KEYS:
                    row[key.replace("-", "_")] = result["headers"].get(key, "")
                rows.append(row)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return {"rows": len(rows),
            "historical_previous_html_200": sum(row["role"] == "previous" and row["path"] == "/gallery/"
                                                and row["status"] == 200 for row in rows),
            "historical_then_current_html_200": sum(row["role"] == "then_current" and row["path"] == "/gallery/"
                                                    and row["status"] == 200 for row in rows),
            "errors": sum(row["status"] == "ERROR" for row in rows),
            "sample_count_per_role_path": repeats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(run(args.output, repeats=args.repeats), ensure_ascii=False))
