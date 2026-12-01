"""SP-04 CDN 외부 경로 안전 검사 (읽기 전용, 배포·삭제 명령 없음).

인벤토리에 명시한 별도 테스트 프로젝트 `codygallery-sp04-*` URL만 검사한다.
공개 작품 제거가 확인되기 전에는 운영 완료로 기록하지 않는다.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MARKER = b"SP04-DELETE-CANDIDATE-SYNTHETIC"
DESTINATION = b"https://example.invalid/a"
PATHS = ("/gallery/", "/catalog.json", "/images/card.svg", "/sitemap.xml")
FIXTURE_FILES = {
    "/gallery/": "gallery/index.html",
    "/catalog.json": "catalog.json",
    "/images/card.svg": "images/card.svg",
    "/sitemap.xml": "sitemap.xml",
}
FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"
EXPECTED_BODIES = {
    version: {
        path: (FIXTURE_ROOT / version / relative).read_bytes()
        for path, relative in FIXTURE_FILES.items()
    }
    for version in ("v1", "v2")
}
PHASES = {
    "v1_published": {"canonical": "exposed", "old_deploy": "exposed"},
    "v2_published": {"canonical": "safe", "old_deploy": "exposed", "new_deploy": "safe"},
    "old_deleted": {"canonical": "safe", "old_deploy": "removed", "new_deploy": "safe"},
}


def validate_inventory(raw: dict) -> tuple[str, dict[str, str]]:
    project = raw.get("project", "")
    if not isinstance(project, str) or not re.fullmatch(r"codygallery-sp04-[a-z0-9]{6,24}", project):
        raise ValueError("disposable_sp04_project_required")
    routes = raw.get("urls")
    if not isinstance(routes, dict) or not routes:
        raise ValueError("urls_required")
    for role, url in routes.items():
        if role not in {"canonical", "old_deploy", "new_deploy", "preview_alias"}:
            raise ValueError("invalid_role")
        if not isinstance(url, str):
            raise ValueError("invalid_url")
        parts = urlsplit(url)
        host = parts.hostname or ""
        allowed = host == f"{project}.pages.dev" or (host.endswith(f".{project}.pages.dev")
            and host.count(".") == 3)
        if (parts.scheme != "https" or not allowed or parts.port is not None
                or parts.username or parts.password or parts.path not in ("", "/")
                or parts.query or parts.fragment):
            raise ValueError("non_disposable_project_or_invalid_url")
    return project, routes


def request(url: str) -> dict:
    start = time.monotonic()
    req = Request(url, headers={"User-Agent": "codygallery-sp04-gate-probe/1"})
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    try:
        with build_opener(NoRedirect()).open(req, timeout=12) as response:
            body = response.read(1024 * 1024 + 1)
            status, headers = response.status, response.headers
    except HTTPError as response:
        body = response.read(1024 * 1024 + 1)
        status, headers = response.code, response.headers
    except (URLError, TimeoutError, OSError) as exc:
        return {"status": "ERROR", "body": b"", "headers": {},
                "error": type(exc).__name__, "duration_ms": round((time.monotonic()-start)*1000, 2)}
    return {"status": status, "body": body,
            "headers": {k.lower(): v for k, v in headers.items()},
            "error": "", "duration_ms": round((time.monotonic()-start)*1000, 2)}


def check_response(role: str, expectation: str, path: str, response: dict) -> tuple[bool, str]:
    status = response["status"]
    body = response["body"]
    if len(body) > 1024 * 1024:
        return False, "oversize_response"
    if expectation == "removed":
        if status in (404, 410) and MARKER not in body and DESTINATION not in body:
            return True, "deployment_gone"
        return False, "old_deployment_still_reachable_or_unknown"
    if status != 200:
        return False, "expected_http_200"
    if expectation == "exposed":
        expected = EXPECTED_BODIES["v1"][path]
        return (body == expected), "old_fixture_exact" if body == expected else "old_fixture_mismatch"
    if expectation == "safe":
        clean = MARKER not in body and DESTINATION not in body
        exact = body == EXPECTED_BODIES["v2"][path]
        return clean and exact, ("safe_fixture_exact" if clean and exact
                                 else "deleted_content_reexposed" if not clean else "safe_fixture_mismatch")
    raise ValueError("invalid_expectation")


def run(inventory_file: Path, output: Path, *, phase: str, repeats: int = 5) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    if phase not in PHASES or not (1 <= repeats <= 20):
        raise ValueError("invalid_phase_or_repeats")
    project, routes = validate_inventory(json.loads(inventory_file.read_text(encoding="utf-8")))
    required = PHASES[phase]
    if any(role not in routes for role in required):
        raise ValueError("missing_required_deployment_url")
    checks = dict(required)
    if "preview_alias" in routes:
        checks["preview_alias"] = "removed" if phase == "old_deleted" else "exposed"
    rows = []
    for i in range(repeats):
        for role, expectation in checks.items():
            for path in PATHS:
                base = routes[role].rstrip("/")
                url = base + path + (f"?sp04-probe={i}" if i % 2 else "")
                response = request(url)
                passed, note = check_response(role, expectation, path, response)
                headers = response["headers"]
                rows.append({
                    "utc": datetime.now(timezone.utc).isoformat(), "phase": phase,
                    "role": role, "path": path, "repeat": i + 1,
                    "query_variant": "query_nonce" if i % 2 else "queryless",
                    "expected": expectation, "status": response["status"],
                    "bytes": len(response["body"]),
                    "sha256": sha256(response["body"]).hexdigest(),
                    "cf_cache_status": headers.get("cf-cache-status", ""),
                    "cache_control": headers.get("cache-control", ""),
                    "age": headers.get("age", ""),
                    "cf_ray": headers.get("cf-ray", ""),
                    "x_robots_tag": headers.get("x-robots-tag", ""),
                    "elapsed_ms": response["duration_ms"],
                    "pass": passed, "note": note, "error": response["error"]})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    summary = {"project": project, "phase": phase,
               "total": len(rows), "passed": sum(x["pass"] for x in rows),
               "status": "PASS" if all(x["pass"] for x in rows) else "FAIL",
               "scope": "disposable Cloudflare Pages project fixture only; live HTTP GET"}
    output.with_suffix(".summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--phase", choices=tuple(PHASES), required=True)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    result = run(args.inventory, args.output, phase=args.phase, repeats=args.repeats)
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
