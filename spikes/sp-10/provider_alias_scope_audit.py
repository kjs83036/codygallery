"""SP-04/SP-10 Cloudflare Pages 별칭 경로의 독립 CLI 조회(삭제 기능 없음).

Production 목록, Preview 목록, 프로젝트 도메인을 같은 읽기 전용 구간에
조회하여 Preview 분기 별칭과 사용자 설정 도메인의 잠재 연결을 점검한다.
별칭 API의 null을 []로 바꾸거나 배포 삭제 승인을 만들지 않는다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess

from provider_removal_preflight import CURRENT_ID, OLD_IDS, PROJECT, _validated_deployments


def inspect(known: object, production: object, preview: object, projects: object) -> dict:
    """관리 대상 한 프로젝트의 도메인·Preview 경로만 검증한다."""
    baseline = _validated_deployments(known)
    live = _validated_deployments(production)
    blockers = []
    if baseline != live or set(live) != OLD_IDS | {CURRENT_ID}:
        blockers.append("provider_production_inventory_changed")
    if (CURRENT_ID not in baseline or baseline[CURRENT_ID]["Source"] != "e3ea6a7"
            or any(ident not in baseline or baseline[ident]["Source"] != "d01a4aa"
                   for ident in OLD_IDS)):
        blockers.append("provider_baseline_source_unverified")
    if (not isinstance(preview, list) or preview):
        blockers.append("preview_deployments_present_or_unverified")
    if not isinstance(projects, list):
        blockers.append("provider_project_list_invalid")
        selected = []
    else:
        selected = [x for x in projects if isinstance(x, dict)
                    and x.get("Project Name") == PROJECT]
    if (len(selected) != 1
            or selected[0].get("Project Domains") != f"{PROJECT}.pages.dev"):
        blockers.append("project_domains_changed_or_unverified")
    return {
        "project": PROJECT,
        "operation": "READ_ONLY_ALIAS_SCOPE_AUDIT",
        "status": "PASS_SCOPE_ONLY" if not blockers else "BLOCKED",
        "blockers": sorted(set(blockers)),
        "production_ids": sorted(live),
        "preview_count": len(preview) if isinstance(preview, list) else None,
        "canonical_identity_source": "provider-preflight-004",
        "alias_null_interpretation": "UNVERIFIED",
        "delete_executed": False,
        "deletion_approved": False,
    }


def _wrangler_json(args: list[str]) -> object:
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if npx is None:
        raise RuntimeError("wrangler_cli_unavailable")
    command = [npx, "--no-install", "wrangler", "pages", *args, "--json"]
    result = subprocess.run(command, check=False, capture_output=True, text=True,
                            encoding="utf-8", timeout=45)
    if result.returncode != 0:
        # 인증/CLI 오류의 stderr는 비밀이나 다른 계정 정보를 포함할 수 있다.
        raise RuntimeError("wrangler_readonly_query_failed")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("wrangler_readonly_invalid_json") from None


def collect() -> dict:
    target = ["deployment", "list", "--project-name", PROJECT]
    return {
        "production": _wrangler_json([*target, "--environment", "production"]),
        "preview": _wrangler_json([*target, "--environment", "preview"]),
        "projects": _wrangler_json(["project", "list"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("output_already_exists")
    baseline = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
    snapshot = collect()
    report = inspect(baseline, **snapshot)
    report["observed_utc"] = datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({"status": report["status"], "blockers": report["blockers"]},
                     ensure_ascii=False))
    if report["status"] != "PASS_SCOPE_ONLY":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
