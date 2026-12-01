"""이번 실험에서 새로 만든 SP-04 Pages 프로젝트의 제거 전 읽기 전용 게이트.

공급자 목록 순서만으로 활성 배포를 추측하지 않고 실제 V2 원격 본문
검증 증거와 배포 UUID·소스·preview 부재를 함께 확인한다. 삭제 기능은 없다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess


PROJECT = re.compile(r"codygallery-sp04-[a-z0-9]{6,24}\Z")
OWNED_EXPERIMENT = "codygallery-sp04-1201safe"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


def inspect(project: str, old_id: str, current_id: str,
            production: object, preview: object, projects: object,
            remote_v2: object) -> dict:
    if (not isinstance(project, str) or not PROJECT.fullmatch(project)
            or project != OWNED_EXPERIMENT
            or not isinstance(old_id, str) or not UUID.fullmatch(old_id)
            or not isinstance(current_id, str) or not UUID.fullmatch(current_id)
            or old_id == current_id):
        raise ValueError("disposable_project_or_deployment_identity_invalid")
    blockers = []
    if not isinstance(production, list) or len(production) != 2:
        blockers.append("unexpected_production_inventory")
    else:
        by_id = {item.get("Id"): item for item in production if isinstance(item, dict)}
        if len(by_id) != 2 or set(by_id) != {old_id, current_id}:
            blockers.append("production_id_drift")
        else:
            for ident, source in ((old_id, "1111111"), (current_id, "2222222")):
                deployment = by_id[ident]
                expected = f"https://{ident[:8]}.{project}.pages.dev"
                if (deployment.get("Environment") != "Production"
                        or deployment.get("Branch") != "main"
                        or deployment.get("Source") != source
                        or deployment.get("Deployment") != expected):
                    blockers.append("deployment_metadata_drift")
    if not isinstance(preview, list) or preview:
        blockers.append("preview_alias_scope_unverified")
    if (not isinstance(projects, list) or sum(
        isinstance(item, dict) and item.get("Project Name") == project
        and item.get("Project Domains") == f"{project}.pages.dev"
        for item in projects
    ) != 1):
        blockers.append("project_domain_unverified")
    if (not isinstance(remote_v2, dict) or remote_v2.get("project") != project
            or remote_v2.get("phase") != "v2_published"
            or type(remote_v2.get("total")) is not int
            or remote_v2["total"] < 60
            or remote_v2.get("passed") != remote_v2["total"]
            or remote_v2.get("status") != "PASS"):
        blockers.append("remote_v2_safety_unverified")
    return {
        "project": project, "operation": "READ_ONLY_ISOLATED_REMOVAL_PREFLIGHT",
        "old_id": old_id, "protected_current_id": current_id,
        "status": "PASS_PRECHECK_ONLY" if not blockers else "BLOCKED",
        "blockers": sorted(set(blockers)),
        "deletion_executed": False, "deletion_approved": False,
        "existing_evidence_project_touched": False,
    }


def wrangler(args: list[str]) -> object:
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if npx is None:
        raise RuntimeError("wrangler_cli_missing")
    result = subprocess.run(
        [npx, "--no-install", "wrangler", "pages", *args, "--json"],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError("wrangler_readonly_query_failed")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("wrangler_readonly_invalid_json") from None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--old-id", required=True)
    parser.add_argument("--current-id", required=True)
    parser.add_argument("--remote-v2-summary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("output_exists")
    target = ["deployment", "list", "--project-name", args.project]
    snapshot = {
        "production": wrangler([*target, "--environment", "production"]),
        "preview": wrangler([*target, "--environment", "preview"]),
        "projects": wrangler(["project", "list"]),
    }
    remote = json.loads(args.remote_v2_summary.read_text(encoding="utf-8"))
    report = inspect(args.project, args.old_id, args.current_id,
                     snapshot["production"], snapshot["preview"],
                     snapshot["projects"], remote)
    report["observed_utc"] = datetime.now(timezone.utc).isoformat()
    report["preview_count"] = len(snapshot["preview"]) if isinstance(snapshot["preview"], list) else None
    report["production_count"] = len(snapshot["production"]) if isinstance(snapshot["production"], list) else None
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "blockers": report["blockers"]}, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS_PRECHECK_ONLY" else 2)


if __name__ == "__main__":
    main()
