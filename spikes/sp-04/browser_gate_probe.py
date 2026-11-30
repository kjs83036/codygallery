"""SP-04 격리 Pages 프로젝트의 새 브라우저·재방문 HTML 안전 확인."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter

from playwright.sync_api import Error, sync_playwright

from cdn_gate_probe import EXPECTED_BODIES, MARKER, DESTINATION, validate_inventory


def run(inventory_path: Path, output: Path, repeats: int = 5) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    if not 1 <= repeats <= 20:
        raise ValueError("invalid_repeats")
    project, urls = validate_inventory(json.loads(inventory_path.read_text(encoding="utf-8")))
    expectations = {
        "canonical": "safe",
        "new_deploy": "safe",
        "old_deploy": "removed",
        "preview_alias": "removed",
    }
    if any(role not in urls for role in expectations):
        raise ValueError("missing_required_role")

    rows = []
    with sync_playwright() as playwright:
        # 기존 사용자 Chrome 프로필은 열지 않고 격리된 Edge 브라우저만 실행한다.
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        try:
            for role, expected in expectations.items():
                for index in range(1, repeats + 1):
                    context = browser.new_context(service_workers="block")
                    try:
                        page = context.new_page()
                        url = urls[role].rstrip("/") + "/gallery/"
                        for visit in ("fresh", "warm_reload"):
                            started = perf_counter()
                            status = "ERROR"
                            body = b""
                            headers = {}
                            error = ""
                            try:
                                response = (page.goto(url, wait_until="domcontentloaded", timeout=20000)
                                            if visit == "fresh"
                                            else page.reload(wait_until="domcontentloaded", timeout=20000))
                                if response is not None:
                                    status = response.status
                                    body = response.body()
                                    headers = response.headers
                            except Error as exc:
                                error = type(exc).__name__
                            passed = (
                                status == 200 and body == EXPECTED_BODIES["v2"]["/gallery/"]
                                if expected == "safe" else
                                status in (404, 410) and MARKER not in body and DESTINATION not in body
                            )
                            rows.append({
                                "utc": datetime.now(timezone.utc).isoformat(),
                                "project": project, "role": role, "visit": visit, "repeat": index,
                                "expected": expected, "status": status, "pass": passed,
                                "elapsed_ms": round((perf_counter() - started) * 1000, 2),
                                "cf_cache_status": headers.get("cf-cache-status", ""),
                                "cache_control": headers.get("cache-control", ""),
                                "error": error,
                            })
                    finally:
                        context.close()
        finally:
            browser.close()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "project": project, "scope": "isolated Edge headless fresh context and warm reload",
        "total": len(rows), "passed": sum(row["pass"] for row in rows),
        "status": "PASS" if all(row["pass"] for row in rows) else "FAIL",
    }
    output.with_suffix(".summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    result = run(args.inventory, args.output, args.repeats)
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
