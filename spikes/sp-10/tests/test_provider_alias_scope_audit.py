"""Cloudflare Pages 별칭 경로 독립 조회: 정상·경계·비밀 비출력."""

from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from provider_alias_scope_audit import PROJECT, collect, inspect
from provider_removal_preflight import CURRENT_ID, OLD_IDS


BASELINE = (
    Path(__file__).resolve().parents[1]
    / "evidence" / "history-removal-002" / "provider-deployments.json"
)


def _data():
    known = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    return known, deepcopy(known), [], [
        {"Project Name": PROJECT, "Project Domains": f"{PROJECT}.pages.dev"},
        {"Project Name": "unrelated-project", "Project Domains": "elsewhere.pages.dev"},
    ]


def test_independent_preview_and_custom_domain_paths_absent_is_scope_only():
    baseline, production, preview, projects = _data()
    result = inspect(baseline, production, preview, projects)
    assert result["status"] == "PASS_SCOPE_ONLY"
    assert result["preview_count"] == 0
    assert set(result["production_ids"]) == OLD_IDS | {CURRENT_ID}
    assert result["alias_null_interpretation"] == "UNVERIFIED"
    assert result["delete_executed"] is False
    assert result["deletion_approved"] is False
    assert "unrelated-project" not in json.dumps(result)


@pytest.mark.parametrize("changed", [
    "preview_added", "preview_incomplete", "custom_domain",
    "project_missing", "project_duplicated", "production_changed",
    "baseline_forged_source",
])
def test_any_possible_alias_route_or_incomplete_inventory_blocks(changed):
    baseline, production, preview, projects = _data()
    if changed == "preview_added":
        preview.append({"Id": "preview-deployment"})
    elif changed == "preview_incomplete":
        preview = None
    elif changed == "custom_domain":
        projects[0]["Project Domains"] += ", custom.example"
    elif changed == "project_missing":
        projects.pop(0)
    elif changed == "project_duplicated":
        projects.append(deepcopy(projects[0]))
    elif changed == "production_changed":
        production.pop()
    elif changed == "baseline_forged_source":
        baseline[0]["Source"] = production[0]["Source"] = "0000000"
    result = inspect(baseline, production, preview, projects)
    assert result["status"] == "BLOCKED"
    assert result["blockers"]
    assert result["deletion_approved"] is False


def test_only_readonly_wrangler_commands_and_cli_errors_are_redacted(monkeypatch):
    commands = []
    baseline, production, _, projects = _data()
    responses = [production, [], projects]

    def fake_run(cmd, **_kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=0, stdout=json.dumps(responses.pop(0)))

    monkeypatch.setattr("provider_alias_scope_audit.shutil.which",
                        lambda name: "npx.cmd" if name == "npx.cmd" else None)
    monkeypatch.setattr("provider_alias_scope_audit.subprocess.run", fake_run)
    output = collect()
    assert inspect(baseline, **output)["status"] == "PASS_SCOPE_ONLY"
    assert commands == [
        ["npx.cmd", "--no-install", "wrangler", "pages", "deployment", "list",
         "--project-name", PROJECT, "--environment", "production", "--json"],
        ["npx.cmd", "--no-install", "wrangler", "pages", "deployment", "list",
         "--project-name", PROJECT, "--environment", "preview", "--json"],
        ["npx.cmd", "--no-install", "wrangler", "pages", "project", "list", "--json"],
    ]
    monkeypatch.setattr(
        "provider_alias_scope_audit.subprocess.run",
        lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="sensitive"),
    )
    with pytest.raises(RuntimeError, match="^wrangler_readonly_query_failed$"):
        collect()
