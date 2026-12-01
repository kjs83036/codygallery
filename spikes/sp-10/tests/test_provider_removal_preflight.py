"""SP-04/SP-10 원격 배포 제거 사전 확인의 안전 경계."""

from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from provider_removal_preflight import (
    CURRENT_ID, OLD_IDS, PROJECT, get_live_deployments, inspect,
    inspect_double_read,
)


BASELINE = (
    Path(__file__).resolve().parents[1]
    / "evidence" / "history-removal-002" / "provider-deployments.json"
)


def fixture():
    known = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    project = {
        "name": PROJECT, "subdomain": f"{PROJECT}.pages.dev",
        "domains": [f"{PROJECT}.pages.dev"],
        "canonical_deployment": {"id": CURRENT_ID},
        "latest_deployment": {"id": CURRENT_ID},
    }
    history = [
        {"id": ident, "environment": "production", "aliases": [],
         "url": f"https://{ident[:8]}.{PROJECT}.pages.dev"}
        for ident in sorted(OLD_IDS)
    ]
    return known, project, history


def test_read_only_gate_blocks_unverified_provider_active_and_aliases():
    known, _, _ = fixture()
    result = inspect(known, known)
    assert result["status"] == "BLOCKED"
    assert result["blockers"] == [
        "historical_aliases_unverified", "provider_active_identity_unverified",
    ]
    assert result["delete_executed"] is False
    assert result["deletion_approved"] is False


def test_verified_snapshot_is_precheck_only_and_never_deletes():
    known, project, history = fixture()
    result = inspect(known, deepcopy(known), project, history)
    assert result["status"] == "PASS_PRECHECK_ONLY"
    assert result["blockers"] == []
    assert result["current_protected_id"] == CURRENT_ID
    assert set(result["historical_candidates"]) == OLD_IDS
    assert (result["delete_executed"], result["deletion_approved"]) == (False, False)


def test_actual_provider_nullable_aliases_remain_unverified():
    """실제 API의 null 별칭을 []로 정규화해 삭제 허용하지 않는다."""
    evidence = Path(__file__).resolve().parents[1] / "evidence" / "provider-preflight-002"
    baseline, _, _ = fixture()
    project = json.loads((evidence / "project.json").read_text(encoding="utf-8"))
    live = json.loads((evidence / "deployments.json").read_text(encoding="utf-8"))
    historical = json.loads((evidence / "historical.json").read_text(encoding="utf-8"))

    assert all(item["aliases"] is None for item in historical)
    result = inspect(baseline, live, project, historical)
    assert result["status"] == "BLOCKED"
    assert result["blockers"] == ["historical_deployment_alias_or_unknown"]
    assert result["current_protected_id"] == CURRENT_ID
    assert result["delete_executed"] is False
    assert result["deletion_approved"] is False


def test_double_read_valid_candidate_is_precheck_only():
    known, project, historical = fixture()
    snapshot = {"project": project, "inventory": known, "previous": historical}
    result = inspect_double_read(known, snapshot, deepcopy(snapshot))
    assert result["status"] == "PASS_PRECHECK_ONLY"
    assert result["provider_state_stable"] is True
    assert result["double_read"] is True
    assert result["delete_executed"] is False
    assert result["deletion_approved"] is False


@pytest.mark.parametrize("changed", ["canonical", "alias", "inventory", "domain"])
def test_double_read_detects_provider_mutation(changed):
    known, project, historical = fixture()
    before = {"project": project, "inventory": known, "previous": historical}
    after = deepcopy(before)
    if changed == "canonical":
        after["project"]["canonical_deployment"]["id"] = next(iter(OLD_IDS))
    elif changed == "alias":
        after["previous"][0]["aliases"] = ["preview." + PROJECT + ".pages.dev"]
    elif changed == "inventory":
        after["inventory"][0]["Source"] = "changed"
    else:
        after["project"]["domains"] = [PROJECT + ".pages.dev", "unexpected.example"]
    result = inspect_double_read(known, before, after)
    assert result["status"] == "BLOCKED"
    assert "provider_changed_during_double_read" in result["blockers"]
    assert result["provider_state_stable"] is False
    assert result["deletion_approved"] is False


def test_double_read_real_nullable_aliases_stay_blocked():
    evidence = Path(__file__).resolve().parents[1] / "evidence" / "provider-preflight-002"
    known, _, _ = fixture()
    snapshot = {
        "project": json.loads((evidence / "project.json").read_text(encoding="utf-8")),
        "inventory": json.loads((evidence / "deployments.json").read_text(encoding="utf-8")),
        "previous": json.loads((evidence / "historical.json").read_text(encoding="utf-8")),
    }
    result = inspect_double_read(known, snapshot, deepcopy(snapshot))
    assert result["status"] == "BLOCKED"
    assert result["provider_state_stable"] is True
    assert result["blockers"] == ["historical_deployment_alias_or_unknown"]


def test_approved_remote_double_read_evidence_still_blocks_deletion():
    """승인형 실제 원격 이중 GET 두 시점 일치와 별칭 null 차단을 회귀로 검증한다."""
    evidence = Path(__file__).resolve().parents[1] / "evidence" / "provider-preflight-004"
    known, _, _ = fixture()
    reads = json.loads((evidence / "double-read.json").read_text(encoding="utf-8"))
    actual = json.loads((evidence / "preflight.json").read_text(encoding="utf-8"))
    assert reads["before"] == reads["after"]
    assert len(reads["after"]["inventory"]) == 3
    assert all(item["aliases"] is None for item in reads["after"]["previous"])
    result = inspect_double_read(known, reads["before"], reads["after"])
    assert result == actual
    assert result["status"] == "BLOCKED"
    assert result["provider_state_stable"] is True
    assert result["blockers"] == ["historical_deployment_alias_or_unknown"]
    assert result["delete_executed"] is False
    assert result["deletion_approved"] is False


def test_double_read_requires_both_complete_snapshots():
    known, _, _ = fixture()
    with pytest.raises(ValueError, match="provider_double_read_invalid"):
        inspect_double_read(known, {"project": {}}, {"project": {}})


@pytest.mark.parametrize("changed", [
    "current_rolled_back", "latest_different", "wrong_project", "wrong_subdomain",
    "missing_domain", "historical_alias", "historical_detail_missing",
    "unexpected_custom_domain",
    "historical_wrong_url", "historical_preview", "inventory_source_changed",
    "unrecognized_deployment", "missing_deployment",
])
def test_fail_closed_on_changed_provider_or_alias(changed):
    known, project, history = fixture()
    live = deepcopy(known)
    if changed == "current_rolled_back":
        project["canonical_deployment"]["id"] = next(iter(OLD_IDS))
    elif changed == "latest_different":
        project["latest_deployment"]["id"] = next(iter(OLD_IDS))
    elif changed == "wrong_project":
        project["name"] = "codygallery-sp01"
    elif changed == "wrong_subdomain":
        project["subdomain"] = "codygallery-sp01.pages.dev"
    elif changed == "missing_domain":
        project["domains"] = []
    elif changed == "unexpected_custom_domain":
        project["domains"].append("unexpected.example.com")
    elif changed == "historical_alias":
        history[0]["aliases"] = ["main.codygallery-sp10-20261130a.pages.dev"]
    elif changed == "historical_detail_missing":
        history.pop()
    elif changed == "historical_wrong_url":
        history[0]["url"] = "https://codygallery-sp01.pages.dev"
    elif changed == "historical_preview":
        history[0]["environment"] = "preview"
    elif changed == "inventory_source_changed":
        live[0]["Source"] = "unknown"
    elif changed == "unrecognized_deployment":
        item = deepcopy(live[0])
        item["Id"] = "d" * 8 + "-" + "d" * 4 + "-" + "d" * 4 + "-" + "d" * 4 + "-" + "d" * 12
        item["Deployment"] = f"https://dddddddd.{PROJECT}.pages.dev"
        live.append(item)
    else:
        live.pop()
    output = inspect(known, live, project, history)
    assert output["status"] == "BLOCKED"
    assert output["blockers"]
    assert output["delete_executed"] is False


@pytest.mark.parametrize("mutator", [
    lambda items: items.append(deepcopy(items[0])),
    lambda items: items[0].update({"Environment": "Preview"}),
    lambda items: items[0].update({"Deployment": "https://attacker.invalid"}),
    lambda items: items[0].update({"Id": "invalid"}),
])
def test_rejects_ambiguous_or_out_of_scope_deployment_metadata(mutator):
    known, _, _ = fixture()
    bad = deepcopy(known)
    mutator(bad)
    with pytest.raises(ValueError):
        inspect(known, bad)


def test_command_is_strictly_read_only_and_failure_is_not_dumped(monkeypatch):
    seen = []

    def fake_run(command, **kwargs):
        seen.append(command)
        return SimpleNamespace(returncode=1, stdout="", stderr="sensitive message")

    monkeypatch.setattr("provider_removal_preflight.shutil.which", lambda name: "npx.cmd")
    monkeypatch.setattr("provider_removal_preflight.subprocess.run", fake_run)
    with pytest.raises(RuntimeError, match="wrangler_deployment_list_failed"):
        get_live_deployments()
    assert seen == [["npx.cmd", "--no-install", "wrangler", "pages", "deployment",
                     "list", "--project-name", PROJECT, "--json"]]


def test_sanitized_live_list_matches_snapshot(monkeypatch):
    known, project, history = fixture()
    monkeypatch.setattr("provider_removal_preflight.shutil.which", lambda name: "npx.cmd")
    monkeypatch.setattr(
        "provider_removal_preflight.subprocess.run",
        lambda *_a, **_k: SimpleNamespace(returncode=0, stdout=json.dumps(known), stderr=""),
    )
    assert inspect(known, get_live_deployments(), project, history)["status"] == "PASS_PRECHECK_ONLY"
