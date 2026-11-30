"""SP-10 전용 Cloudflare Pages 합성 배포의 원격 바이트를 반복 검증한다."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT = re.compile(r"codygallery-sp10-[a-z0-9-]{6,32}\Z")
DEPLOYMENT = re.compile(r"[0-9a-f]{8}\Z")
FILES = ("index.html", "catalog.json")


def run(project: str, deployments: list[str], expected_dir: Path,
        output: Path, repeats: int) -> dict:
    if not PROJECT.fullmatch(project) or repeats < 1 or repeats > 20:
        raise ValueError("invalid_probe_scope")
    if any(not DEPLOYMENT.fullmatch(item) for item in deployments):
        raise ValueError("invalid_deployment_id")
    expected = {name: (expected_dir / name).read_bytes() for name in FILES}
    bases = [f"https://{project}.pages.dev"] + [
        f"https://{item}.{project}.pages.dev" for item in deployments
    ]
    rows = []
    for base in bases:
        for name in FILES:
            for attempt in range(1, repeats + 1):
                url = f"{base}/{name}"
                status = 0
                body = b""
                error = ""
                try:
                    request = Request(url, headers={"User-Agent": "codygallery-sp10-probe/1"})
                    with urlopen(request, timeout=10) as response:
                        status = response.status
                        body = response.read()
                except HTTPError as exc:
                    status = exc.code
                    body = exc.read()
                except URLError as exc:
                    error = type(exc.reason).__name__
                rows.append({
                    "url": url,
                    "attempt": attempt,
                    "status": status,
                    "sha256": sha256(body).hexdigest() if body else "",
                    "expected_sha256": sha256(expected[name]).hexdigest(),
                    "bytes_equal": status == 200 and body == expected[name],
                    "error": error,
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
        "passed": sum(bool(row["bytes_equal"]) for row in rows),
        "status": "PASS" if all(row["bytes_equal"] for row in rows) else "FAIL",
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
    args = parser.parse_args()
    result = run(args.project, args.deployment, args.expected_dir, args.output, args.repeats)
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
