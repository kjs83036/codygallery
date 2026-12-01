"""Cloudflare Pages 공급자 API에서 SP-10 실험 프로젝트의 읽기 전용 증거를 수집한다.

계정 ID·토큰은 환경변수로만 받고 출력하거나 결과 파일에 저장하지 않는다.
삭제·배포·purge·설정 변경 HTTP 요청은 구현하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from provider_removal_preflight import OLD_IDS, PROJECT, inspect_double_read


HEX32 = re.compile(r"[0-9a-f]{32}\Z")


def api_get(account_id: str, token: str, path: str) -> dict:
    if not HEX32.fullmatch(account_id) or not token or not path.startswith("/pages/projects/"):
        raise ValueError("cloudflare_api_scope_or_credentials_invalid")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}{path}"
    request = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "codygallery-sp10-readonly-preflight/1",
    }, method="GET")
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except HTTPError as exc:
        # API 오류 본문·헤더에는 계정 정보가 있을 수 있어 저장하지 않는다.
        raise RuntimeError(f"cloudflare_api_http_{exc.code}") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError("cloudflare_api_unavailable") from None
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise RuntimeError("cloudflare_api_unsuccessful")
    return payload


def sanitize_project(payload: dict) -> dict:
    raw = payload.get("result")
    if not isinstance(raw, dict):
        raise ValueError("provider_project_result_missing")
    raw_domains = raw.get("domains")
    # 보호 환경의 공개 증거로 다른 계정 도메인 목록을 복제하지 않는다.
    verified_domains = ([f"{PROJECT}.pages.dev"] if raw_domains == [f"{PROJECT}.pages.dev"]
                        else None)
    canonical = raw.get("canonical_deployment")
    latest = raw.get("latest_deployment")
    return {
        "name": raw.get("name"), "subdomain": raw.get("subdomain"),
        "domains": verified_domains,
        "canonical_deployment": {"id": canonical.get("id") if isinstance(canonical, dict) else None},
        "latest_deployment": {"id": latest.get("id") if isinstance(latest, dict) else None},
    }


def sanitize_deployment(payload: dict) -> dict:
    raw = payload.get("result")
    if not isinstance(raw, dict):
        raise ValueError("provider_deployment_result_missing")
    return {"id": raw.get("id"), "environment": raw.get("environment"),
            "url": raw.get("url"), "aliases": raw.get("aliases")}


def sanitize_inventory(payload: dict) -> list[dict]:
    items = payload.get("result")
    info = payload.get("result_info")
    # 10개보다 많다면 일부만 검사하는 실수를 막는다.
    if (not isinstance(items, list) or not isinstance(info, dict)
            or type(info.get("total_count")) is not int
            or info["total_count"] != len(items)
            or len(items) > 10):
        raise ValueError("provider_inventory_incomplete")
    result = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid_provider_deployment")
        identifier = item.get("id")
        trigger = item.get("deployment_trigger") or {}
        meta = trigger.get("metadata") if isinstance(trigger, dict) else {}
        sha = meta.get("commit_hash") if isinstance(meta, dict) else None
        # 직접 업로드된 Pages source SHA는 7자리까지 포함되므로 기존 CLI와 맞춘다.
        source = sha[:7] if isinstance(sha, str) and len(sha) >= 7 else ""
        result.append({
            "Id": identifier,
            "Environment": "Production" if item.get("environment") == "production" else item.get("environment"),
            "Branch": meta.get("branch") if isinstance(meta, dict) else None,
            "Source": source,
            "Deployment": item.get("url"),
        })
    return result


def collect(account_id: str, token: str) -> dict:
    prefix = f"/pages/projects/{PROJECT}"
    project = sanitize_project(api_get(account_id, token, prefix))
    inventory = sanitize_inventory(api_get(
        account_id, token, f"{prefix}/deployments?env=production&page=1&per_page=10",
    ))
    previous = [
        sanitize_deployment(api_get(account_id, token, f"{prefix}/deployments/{item}"))
        for item in sorted(OLD_IDS)
    ]
    return {"project": project, "inventory": inventory, "previous": previous}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise ValueError("output_directory_already_exists")
    account_id = os.environ.get("SP10_CLOUDFLARE_ACCOUNT_ID", "")
    token = os.environ.get("SP10_CLOUDFLARE_API_TOKEN", "")
    if not HEX32.fullmatch(account_id) or not token:
        raise RuntimeError("protected_cloudflare_credentials_unavailable")
    before = collect(account_id, token)
    after = collect(account_id, token)
    expected = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
    report = inspect_double_read(expected, before, after)
    args.output_dir.mkdir(parents=True)
    for key, filename in (("project", "project.json"),
                          ("inventory", "deployments.json"),
                          ("previous", "historical.json")):
        (args.output_dir / filename).write_text(
            json.dumps(after[key], ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
    (args.output_dir / "double-read.json").write_text(
        json.dumps({"before": before, "after": after},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    (args.output_dir / "preflight.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(json.dumps({"status": report["status"], "blockers": report["blockers"]},
                     ensure_ascii=False))
    if report["status"] != "PASS_PRECHECK_ONLY":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
