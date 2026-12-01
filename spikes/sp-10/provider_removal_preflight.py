"""SP-04/SP-10 증거용 Pages 배포의 삭제 대상 사전 점검 (읽기 전용).

이 모듈에는 삭제 API·Wrangler delete 실행 경로가 없다. 목록 순서나 공개 본문만으로
활성 배포를 추정하지 않으며, 공급자 프로젝트/배포 상세가 없으면 차단한다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess


PROJECT = "codygallery-sp10-20261130a"
CURRENT_ID = "23f0d23b-7bd3-4e60-8314-292ef74cc9e3"
OLD_IDS = frozenset({
    "8c70d695-6724-4ae6-acfe-06948f9037e5",
    "1c5eac80-3868-4dfa-8230-8e7b15e014c5",
})
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
FIELDS = frozenset({"Id", "Environment", "Branch", "Source", "Deployment"})


def _validated_deployments(value: object) -> dict[str, dict]:
    if not isinstance(value, list) or not value or len(value) > 20:
        raise ValueError("provider_deployments_invalid")
    result = {}
    for raw in value:
        if not isinstance(raw, dict) or not FIELDS.issubset(raw):
            raise ValueError("provider_deployment_fields_missing")
        ident = raw["Id"]
        if not isinstance(ident, str) or not UUID.fullmatch(ident) or ident in result:
            raise ValueError("duplicate_or_invalid_deployment_id")
        if (raw["Deployment"] != f"https://{ident[:8]}.{PROJECT}.pages.dev"
                or raw["Environment"] != "Production"
                or raw["Branch"] != "main"
                or not isinstance(raw["Source"], str)):
            raise ValueError("deployment_scope_mismatch")
        result[ident] = {name: raw[name] for name in FIELDS}
    return result


def inspect(known: object, live: object, project: object | None = None,
            deployment_details: object | None = None) -> dict:
    """공급자 읽기 전용 증거의 고정 대상·활성 세대·별칭 일치를 검증한다."""
    known_items = _validated_deployments(known)
    live_items = _validated_deployments(live)
    expected_ids = OLD_IDS | {CURRENT_ID}
    blockers = []

    if set(known_items) != expected_ids:
        raise ValueError("unexpected_baseline_inventory")
    if live_items != known_items:
        blockers.append("provider_inventory_changed")
    if known_items[CURRENT_ID]["Source"] != "e3ea6a7" or any(
        known_items[ident]["Source"] != "d01a4aa" for ident in OLD_IDS
    ):
        blockers.append("baseline_source_mismatch")

    if project is None:
        blockers.append("provider_active_identity_unverified")
    elif (not isinstance(project, dict) or project.get("name") != PROJECT
          or project.get("subdomain") != f"{PROJECT}.pages.dev"):
        blockers.append("project_detail_mismatch")
    else:
        canonical = project.get("canonical_deployment")
        latest = project.get("latest_deployment")
        if (not isinstance(canonical, dict) or canonical.get("id") != CURRENT_ID
                or not isinstance(latest, dict) or latest.get("id") != CURRENT_ID):
            blockers.append("active_or_latest_deployment_changed")
        domains = project.get("domains")
        if (not isinstance(domains, list)
                or domains != [f"{PROJECT}.pages.dev"]):
            blockers.append("project_domains_unverified")

    if deployment_details is None:
        blockers.append("historical_aliases_unverified")
    elif not isinstance(deployment_details, list) or len(deployment_details) != len(OLD_IDS):
        blockers.append("historical_deployment_details_incomplete")
    else:
        details = {}
        for item in deployment_details:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                blockers.append("historical_deployment_details_invalid")
                break
            if item["id"] in details:
                blockers.append("historical_deployment_duplicate")
                break
            details[item["id"]] = item
        if set(details) != OLD_IDS:
            blockers.append("historical_deployment_identity_mismatch")
        else:
            for ident, item in details.items():
                if (item.get("environment") != "production"
                        or item.get("url") != live_items.get(ident, {}).get("Deployment")):
                    blockers.append("historical_deployment_metadata_mismatch")
                if item.get("aliases") != []:
                    blockers.append("historical_deployment_alias_or_unknown")

    return {
        "project": PROJECT,
        "operation": "READ_ONLY_PREFLIGHT",
        "status": "BLOCKED" if blockers else "PASS_PRECHECK_ONLY",
        "blockers": sorted(set(blockers)),
        "baseline_ids": sorted(known_items),
        "observed_ids": sorted(live_items),
        "current_protected_id": CURRENT_ID,
        "historical_candidates": sorted(OLD_IDS),
        "delete_executed": False,
        "deletion_approved": False,
    }


def inspect_double_read(known: object, before: dict, after: dict) -> dict:
    """공급자 신원을 연속 두 번 조회해 변경·부분 조회 시 삭제 검토를 차단한다."""
    required = {"project", "inventory", "previous"}
    if (not isinstance(before, dict) or not isinstance(after, dict)
            or set(before) != required or set(after) != required):
        raise ValueError("provider_double_read_invalid")
    first = inspect(known, before["inventory"], before["project"], before["previous"])
    second = inspect(known, after["inventory"], after["project"], after["previous"])
    blockers = set(first["blockers"]) | set(second["blockers"])
    stable = before == after
    if not stable:
        blockers.add("provider_changed_during_double_read")
    second.update({
        "status": "BLOCKED" if blockers else "PASS_PRECHECK_ONLY",
        "blockers": sorted(blockers),
        "double_read": True,
        "provider_state_stable": stable,
    })
    return second


def get_live_deployments() -> object:
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if not npx:
        raise RuntimeError("wrangler_cli_unavailable")
    command = [npx, "--no-install", "wrangler", "pages", "deployment", "list",
               "--project-name", PROJECT, "--json"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=45,
                            check=False, encoding="utf-8")
    if result.returncode != 0:
        # CLI 오류 메시지에는 사용자 환경 정보가 포함될 수 있어 그대로 저장하지 않는다.
        raise RuntimeError("wrangler_deployment_list_failed")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("wrangler_invalid_json") from None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--provider-project", type=Path)
    parser.add_argument("--provider-old-deployments", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("output_already_exists")
    baseline = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
    project = (json.loads(args.provider_project.read_text(encoding="utf-8-sig"))
               if args.provider_project else None)
    details = (json.loads(args.provider_old_deployments.read_text(encoding="utf-8-sig"))
               if args.provider_old_deployments else None)
    output = inspect(baseline, get_live_deployments(), project, details)
    output["observed_utc"] = datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    print(json.dumps({"status": output["status"], "blockers": output["blockers"]},
                     ensure_ascii=False))
    if output["status"] != "PASS_PRECHECK_ONLY":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
