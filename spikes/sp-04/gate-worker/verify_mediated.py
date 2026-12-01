"""합성 정적 shell과 매 요청 안전 원장을 거치는 카탈로그/이미지 원격 검증.

합성 Worker의 공개 HTTPS만 읽으며 제어·배포·삭제 요청은 하지 않는다.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


BASE = "https://cg-sp04-do-gate-1201.sktlrkan.workers.dev"
SHELL_PATHS = ("/", "/app.mjs", "/catalog.mjs", "/styles.css")
API_PATHS = ("/api/catalog", "/api/images/card.svg")
V2_CATALOG = b'{"version":"v2","items":[]}'
FORBIDDEN = b"SP04-GATE-SYNTHETIC-DELETE-CANDIDATE"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def inspect(path: str, *, nonce: int | None = None) -> dict:
    if path not in (*SHELL_PATHS, *API_PATHS):
        raise ValueError("unapproved_path")
    if nonce is not None and (type(nonce) is not int or nonce not in range(5)):
        raise ValueError("invalid_nonce")
    url = BASE + path + (f"?sp04-mediat={nonce}" if nonce is not None else "")
    req = Request(url, headers={"User-Agent": "codygallery-sp04-mediated/1"}, method="GET")
    try:
        with build_opener(NoRedirect()).open(req, timeout=12) as response:
            code, body, headers = response.status, response.read(65537), response.headers
    except HTTPError as err:
        code, body, headers = err.code, err.read(65537), err.headers
    except (URLError, OSError, TimeoutError):
        return {"path": path, "utc": datetime.now(timezone.utc).isoformat(),
                "status": "ERROR", "passed": False, "error": "network_unavailable"}
    result = {
        "path": path,
        "utc": datetime.now(timezone.utc).isoformat(),
        "status": code,
        "bytes": len(body),
        "sha256": sha256(body).hexdigest(),
        "contains_deleted_marker": FORBIDDEN in body,
        "cache_control": headers.get("Cache-Control", ""),
        "content_type": headers.get("Content-Type", ""),
        "generation": headers.get("X-Synthetic-Safety-Generation", ""),
        "colo": headers.get("CF-Ray", "").rsplit("-", 1)[-1],
        "error": "",
    }
    result["passed"] = passes(path, code, body, headers)
    return result


def passes(path: str, status: int, body: bytes, headers) -> bool:
    if len(body) > 65536 or FORBIDDEN in body:
        return False
    if path in SHELL_PATHS:
        if status != 200 or not body or b"/api/images/card.svg" in body:
            return False
        if path == "/":
            return (b'<script type="module"' in body
                    and b"/api/catalog" not in body
                    and b"connect-src 'self'" in body)
        if path == "/catalog.mjs":
            return b'"/api/catalog"' in body and b'cache: "no-store"' in body
        return True
    if not headers.get("Cache-Control", "").startswith("no-store"):
        return False
    if headers.get("X-Synthetic-Safety-Generation") != "5":
        return False
    if path == "/api/catalog":
        return (status == 200 and body == V2_CATALOG
                and headers.get("Content-Type", "").startswith("application/json"))
    return (status == 404 and body == b"not found"
            and headers.get("Content-Type", "").startswith("text/plain"))


def run(output: Path, repeats: int = 5) -> dict:
    if output.exists() or repeats != 5:
        raise ValueError("fresh_evidence_and_five_repeats_required")
    rows = []
    for attempt in range(repeats):
        for path in (*SHELL_PATHS, *API_PATHS):
            row = inspect(path, nonce=attempt if attempt % 2 else None)
            row["attempt"] = attempt + 1
            rows.append(row)
    report = {
        "scope": "isolated free Worker static shell and DO gated JSON/image; read-only GET",
        "expected_generation": 5,
        "status": "PASS" if all(row["passed"] for row in rows) else "FAIL",
        "passed": sum(bool(row["passed"]) for row in rows),
        "total": len(rows),
        "colos": sorted({row["colo"] for row in rows if row.get("colo")}),
        "by_status": dict(Counter(str(row["status"]) for row in rows)),
        "samples": rows,
        "deploy_or_control_executed": False,
        "real_student_content_or_pages_history": "NOT_RUN",
    }
    output.mkdir(parents=True)
    (output / "result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "passed": report["passed"],
                      "total": report["total"], "colos": report["colos"]},
                     ensure_ascii=False))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    raise SystemExit(0 if result["status"] == "PASS" else 2)
