"""SP-10 전용 Cloudflare Pages 합성 배포의 원격 바이트를 반복 검증한다."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


PROJECT = re.compile(r"codygallery-sp10-[a-z0-9-]{6,32}\Z")
DEPLOYMENT = re.compile(r"[0-9a-f]{8}\Z")
FILES = ("index.html", "catalog.json")
MAX_BODY = 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def run(project: str, deployments: list[str], expected_dir: Path,
        output: Path, repeats: int, *, expect_history_removed: bool = False) -> dict:
    if not PROJECT.fullmatch(project) or repeats < 1 or repeats > 20:
        raise ValueError("invalid_probe_scope")
    if any(not DEPLOYMENT.fullmatch(item) for item in deployments):
        raise ValueError("invalid_deployment_id")
    if expect_history_removed and not deployments:
        raise ValueError("historical_deployment_required")
    expected = {name: (expected_dir / name).read_bytes() for name in FILES}
    bases = [("canonical", f"https://{project}.pages.dev")] + [
        ("historical", f"https://{item}.{project}.pages.dev") for item in deployments
    ]
    opener = build_opener(NoRedirect())
    rows = []
    for role, base in bases:
        for name in FILES:
            for attempt in range(1, repeats + 1):
                # Cloudflare Pages는 /index.html을 /로 308 정규화할 수 있다.
                # 원본 호스트의 루트를 직접 조회해 외부 리다이렉트를 허용하지 않는다.
                url = base + ("/" if name == "index.html" else f"/{name}")
                status = 0
                body = b""
                error = ""
                try:
                    request = Request(url, headers={"User-Agent": "codygallery-sp10-probe/1"})
                    with opener.open(request, timeout=10) as response:
                        status = response.status
                        body = response.read(MAX_BODY + 1)
                except HTTPError as exc:
                    status = exc.code
                    body = exc.read(MAX_BODY + 1)
                except (URLError, OSError, TimeoutError) as exc:
                    error = type(exc).__name__
                matches = status == 200 and body == expected[name]
                removed = (status in (404, 410) and len(body) <= MAX_BODY
                           and b"https://example.invalid/" not in body
                           and "SP-10 합성 갤러리".encode("utf-8") not in body)
                expected_removal = expect_history_removed and role == "historical"
                rows.append({
                    "url": url,
                    "attempt": attempt,
                    "status": status,
                    "sha256": sha256(body).hexdigest() if body else "",
                    "expected_sha256": sha256(expected[name]).hexdigest(),
                    "bytes_equal": matches,
                    "error": error,
                    "role": role,
                    "expected": "removed" if expected_removal else "exact_bytes",
                    "pass": removed if expected_removal else matches,
                })
    output.mkdir(parents=True)
    with (output / "responses.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "project": project,
        "deployments": deployments,
        "repeats": repeats,
        "total": len(rows),
        "passed": sum(bool(row["pass"]) for row in rows),
        "status": "PASS" if all(row["pass"] for row in rows) else "FAIL",
        "mode": "history_removed" if expect_history_removed else "exact_bytes",
    }
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--deployment", action="append", default=[])
    parser.add_argument("--expected-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--expect-history-removed", action="store_true")
    args = parser.parse_args()
    result = run(
        args.project, args.deployment, args.expected_dir, args.output, args.repeats,
        expect_history_removed=args.expect_history_removed,
    )
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
