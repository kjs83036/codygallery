"""승인형 합성 Worker 배포 전에 기존 Cloudflare 토큰의 읽기 범위를 확인한다."""

from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


def verify_account_scripts(account: str, token: str, opener=urlopen) -> str:
    if not account or not token:
        return "BLOCKED_CF_WORKER_SECRET_MISSING"
    # 비밀값·API 본문·URL을 로그에 기록하지 않는다.
    url = f"https://api.cloudflare.com/client/v4/accounts/{quote(account, safe='')}/workers/scripts"
    request = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "CodyGallery-SP10-Preflight/1.0",
    })
    try:
        with opener(request, timeout=15) as response:
            if response.status != 200:
                return f"BLOCKED_CF_WORKER_SCRIPTS_READ_HTTP_{response.status}"
            payload = json.load(response)
    except HTTPError as exc:
        return f"BLOCKED_CF_WORKER_SCRIPTS_READ_HTTP_{exc.code}"
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return "BLOCKED_CF_WORKER_SCRIPTS_READ_RESPONSE"
    if not isinstance(payload, dict) or payload.get("success") is not True:
        return "BLOCKED_CF_WORKER_SCRIPTS_READ_RESPONSE"
    return "PASS_CF_WORKER_SCRIPTS_READ"


if __name__ == "__main__":
    outcome = verify_account_scripts(
        os.environ.get("CF_ACCOUNT", ""), os.environ.get("CF_TOKEN", "")
    )
    print(outcome)
    raise SystemExit(0 if outcome.startswith("PASS_") else 2)
