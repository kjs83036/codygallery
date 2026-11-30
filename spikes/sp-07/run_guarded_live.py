"""SP-07 연결 IP 고정 실험: 소유한 SP-04 V2 HTML만 3회 확인."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from guarded_http import GuardError, guarded_fetch


OWNED_URL = "https://codygallery-sp04-20261130a.pages.dev/gallery/"
EXPECTED = (
    Path(__file__).resolve().parents[1] / "sp-04" / "fixtures" / "v2"
    / "gallery" / "index.html"
).read_bytes()


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    results = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "owned Cloudflare Pages SP-04 V2 gallery only",
        "network": "actual DNS + direct socket to vetted pinned public IP",
        "checks": results,
        "status": "IN_PROGRESS",
    }
    try:
        for repeat in range(1, 4):
            try:
                response = guarded_fetch(OWNED_URL)
                passed = (
                    response.final_status == 200
                    and response.redirect_count == 0
                    and sha256(response.body).digest() == sha256(EXPECTED).digest()
                )
                results.append({
                    "case": f"owned_https_pinned_{repeat}",
                    "pass": passed,
                    "status": response.final_status,
                    "bytes": len(response.body),
                    "redirect_count": response.redirect_count,
                    "resolved_hops": response.resolved_hops,
                })
            except GuardError as exc:
                results.append({
                    "case": f"owned_https_pinned_{repeat}", "pass": False,
                    "reason": str(exc),
                })
        report["status"] = "PASS" if all(row["pass"] for row in results) else "FAIL"
    finally:
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    outcome = run(args.output)
    print(json.dumps({
        "status": outcome["status"],
        "passed": sum(row["pass"] for row in outcome["checks"]),
        "total": len(outcome["checks"]),
    }, ensure_ascii=False))
    raise SystemExit(0 if outcome["status"] == "PASS" else 2)
