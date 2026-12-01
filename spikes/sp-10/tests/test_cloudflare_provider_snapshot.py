"""공급자 프로젝트/배포 REST 조회에 대한 비밀 비출력·읽기 전용 제약."""

from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cloudflare_provider_snapshot import api_get, collect, sanitize_inventory
from provider_removal_preflight import CURRENT_ID, OLD_IDS, PROJECT, inspect


BASELINE = (
    Path(__file__).resolve().parents[1]
    / "evidence" / "history-removal-002" / "provider-deployments.json"
)


def test_cloudflare_api_makes_only_get_to_fixed_account_scope(monkeypatch):
    seen = []

    def open_fake(request, timeout):
        seen.append((request.get_method(), request.full_url, timeout))
        return BytesIO(json.dumps({"success": True, "result": {"name": PROJECT}}).encode())

    monkeypatch.setattr("cloudflare_provider_snapshot.urlopen", open_fake)
    value = api_get("b" * 32, "synthetic-test-only", f"/pages/projects/{PROJECT}")
    assert value["success"] is True
    assert seen == [("GET", f"https://api.cloudflare.com/client/v4/accounts/{'b'*32}/pages/projects/{PROJECT}", 15)]


def test_unavailable_account_or_nonproject_path_is_rejected_before_network():
    for account, token, path in (
        ("invalid", "test", f"/pages/projects/{PROJECT}"),
        ("a" * 32, "", f"/pages/projects/{PROJECT}"),
        ("a" * 32, "test", "/users/tokens/verify"),
    ):
        with pytest.raises(ValueError, match="cloudflare_api_scope_or_credentials_invalid"):
            api_get(account, token, path)


def test_http_error_does_not_include_remote_body_or_credentials(monkeypatch):
    def fail(request, timeout):
        raise HTTPError(request.full_url, 403, "sensitive", {}, BytesIO(b"secret"))

    monkeypatch.setattr("cloudflare_provider_snapshot.urlopen", fail)
    with pytest.raises(RuntimeError, match=r"^cloudflare_api_http_403$"):
        api_get("b" * 32, "hidden-token", f"/pages/projects/{PROJECT}")


def test_cloudflare_api_snapshot_matches_safe_baseline_without_raw_fields(monkeypatch):
    baseline = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    mapping = {entry["Id"]: entry for entry in baseline}

    def api_fake(_account, _token, path):
        if path.endswith(PROJECT):
            return {"success": True, "result": {
                "name": PROJECT, "subdomain": f"{PROJECT}.pages.dev",
                "domains": [f"{PROJECT}.pages.dev"],
                "canonical_deployment": {"id": CURRENT_ID, "opaque_secret": "must_not_be_written"},
                "latest_deployment": {"id": CURRENT_ID},
                "opaque_secret": "must_not_be_written",
            }}
        if "/deployments?" in path:
            return {"success": True, "result_info": {"total_count": 3}, "result": [
                {"id": entry["Id"], "environment": "production", "url": entry["Deployment"],
                 "deployment_trigger": {"metadata": {"branch": "main", "commit_hash": entry["Source"] + "f" * 33}},
                 "opaque_secret": "must_not_be_written"}
                for entry in baseline
            ]}
        identifier = path.rsplit("/", 1)[-1]
        return {"success": True, "result": {
            "id": identifier, "environment": "production", "aliases": [],
            "url": mapping[identifier]["Deployment"], "opaque_secret": "must_not_be_written",
        }}

    monkeypatch.setattr("cloudflare_provider_snapshot.api_get", api_fake)
    snapshot = collect("a" * 32, "token")
    assert inspect(baseline, snapshot["inventory"], snapshot["project"],
                   snapshot["previous"])["status"] == "PASS_PRECHECK_ONLY"
    assert set(x["id"] for x in snapshot["previous"]) == OLD_IDS
    assert "must_not_be_written" not in json.dumps(snapshot)


def test_incomplete_provider_pagination_is_rejected():
    with pytest.raises(ValueError, match="provider_inventory_incomplete"):
        sanitize_inventory({"result": [{"id": "partial"}],
                            "result_info": {"total_count": 3}})


def test_readonly_workflow_restricts_secrets_to_protected_environment():
    source = (
        Path(__file__).resolve().parents[3]
        / ".github" / "workflows" / "sp10-provider-readonly-preflight.yml"
    ).read_text(encoding="utf-8")
    assert "workflow_dispatch:" in source
    assert "if: github.ref == 'refs/heads/main'" in source
    assert "name: sp10-pages-probe" in source
    assert "permissions:\n  contents: read" in source
    assert "persist-credentials: false" in source
    assert "cloudflare_provider_snapshot.py" in source
    assert "cloudflare/wrangler-action" not in source
    for mutation in ("pages deploy", "deployment delete", "project delete",
                     "curl -X DELETE", "curl -X POST", "contents: write"):
        assert mutation not in source
