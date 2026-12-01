"""격리 Pages 이전 배포 제거 전 대상 신원·공개 바이트 fail-closed 검증."""

from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isolated_removal_preflight import inspect


PROJECT = "codygallery-sp04-1201safe"
OLD = "11111111-1111-4111-8111-111111111111"
NEW = "22222222-2222-4222-8222-222222222222"


def sample():
    production = [
        {"Id": ident, "Environment": "Production", "Branch": "main",
         "Source": source, "Deployment": f"https://{ident[:8]}.{PROJECT}.pages.dev"}
        for ident, source in ((OLD, "1111111"), (NEW, "2222222"))
    ]
    projects = [{"Project Name": PROJECT, "Project Domains": f"{PROJECT}.pages.dev"}]
    remote = {"project": PROJECT, "phase": "v2_published", "total": 60,
              "passed": 60, "status": "PASS"}
    return production, [], projects, remote


def test_exact_isolated_identity_and_remote_bytes_pass_precheck_only():
    result = inspect(PROJECT, OLD, NEW, *sample())
    assert result["status"] == "PASS_PRECHECK_ONLY"
    assert not result["deletion_approved"] and not result["deletion_executed"]


@pytest.mark.parametrize("mutation,expected", [
    ("unexpected_deploy", "production_id_drift"),
    ("extra_deploy", "unexpected_production_inventory"),
    ("active_sha_changed", "deployment_metadata_drift"),
    ("unexpected_alias", "preview_alias_scope_unverified"),
    ("missing_project", "project_domain_unverified"),
    ("remote_not_safe", "remote_v2_safety_unverified"),
    ("remote_few_requests", "remote_v2_safety_unverified"),
])
def test_fail_closed_on_identity_or_safety_drift(mutation, expected):
    production, preview, projects, remote = deepcopy(sample())
    if mutation == "unexpected_deploy":
        production[0]["Id"] = "33333333-3333-4333-8333-333333333333"
    elif mutation == "extra_deploy":
        production.append(production[0].copy())
    elif mutation == "active_sha_changed":
        production[1]["Source"] = "0000000"
    elif mutation == "unexpected_alias":
        preview = [{"Branch": "preview"}]
    elif mutation == "missing_project":
        projects = []
    elif mutation == "remote_not_safe":
        remote["passed"] = 59
    elif mutation == "remote_few_requests":
        remote["total"] = remote["passed"] = 4
    result = inspect(PROJECT, OLD, NEW, production, preview, projects, remote)
    assert result["status"] == "BLOCKED"
    assert expected in result["blockers"]
    assert not result["deletion_executed"]


@pytest.mark.parametrize("project", [
    "codygallery-sp10-20261130a", "codygallery-sp04-20261130a",
])
def test_existing_evidence_project_not_accepted(project):
    with pytest.raises(ValueError, match="disposable_project_or_deployment_identity_invalid"):
        inspect(project, OLD, NEW, *sample())
