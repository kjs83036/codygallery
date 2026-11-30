"""기존 AWS 검사 netns에서 소유 Cloudflare preview의 실제 302·상한 검증.

preview 별칭은 일시적으로만 유지되므로 aws_07f_host.py의 명시 옵션에서만 실행한다.
"""

from __future__ import annotations

import json
import sys

sys.path.insert(0, "/app/spikes/sp-07")
from guarded_http import GuardError, guarded_fetch


BASE = "https://sp07-net-20261130.codygallery-sp04-20261130a.pages.dev"
SAFE_BODY = b'{"sp07":"owned-safe"}\n'


def run() -> dict:
    checks: list[dict] = []

    def check(name: str, value: bool, detail: str = "") -> None:
        checks.append({"case": name, "pass": bool(value), "detail": detail})

    try:
        response = guarded_fetch(BASE + "/safe302")
        check("owned_real_302_one_hop_and_body",
              response.final_status == 200 and response.redirect_count == 1
              and response.body == SAFE_BODY)
    except GuardError as exc:
        check("owned_real_302_one_hop_and_body", False, str(exc))

    try:
        guarded_fetch(BASE + "/loop1")
    except GuardError as exc:
        check("owned_real_redirect_loop_rejected",
              str(exc) == "redirect_limit", str(exc))
    else:
        check("owned_real_redirect_loop_rejected", False)

    try:
        guarded_fetch(BASE + "/big")
    except GuardError as exc:
        check("owned_real_oversize_response_rejected",
              str(exc) == "response_too_large", str(exc))
    else:
        check("owned_real_oversize_response_rejected", False)

    return {
        "status": "PASS" if all(item["pass"] for item in checks) else "FAIL",
        "passed": sum(item["pass"] for item in checks),
        "total": len(checks),
        "checks": checks,
        "scope": "owned Cloudflare preview safe302/loop1/big only",
        "private_redirect": "NOT_RUN: Pages rejected reserved destination, returned HTTP 404",
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
