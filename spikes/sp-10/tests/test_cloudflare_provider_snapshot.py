"""공급자 프로젝트/배포 REST 조회에 대한 비밀 비출력·읽기 전용 제약."""

from io import BytesIO
import json
from pathlib import Path
import sys
from copy import deepcopy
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


def test_main_performs_double_read_and_preserves_fail_closed_evidence(
    tmp_path, monkeypatch,
):
    import cloudflare_provider_snapshot as snapshot_module

    baseline = json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    project = {
        "name": PROJECT, "subdomain": f"{PROJECT}.pages.dev",
        "domains": [f"{PROJECT}.pages.dev"],
        "canonical_deployment": {"id": CURRENT_ID},
        "latest_deployment": {"id": CURRENT_ID},
    }
    historical = [
        {"id": ident, "environment": "production", "aliases": None,
         "url": f"https://{ident[:8]}.{PROJECT}.pages.dev"}
        for ident in sorted(OLD_IDS)
    ]
    sample = {"project": project, "inventory": baseline, "previous": historical}
    calls = []

    def fake_collect(account_id, token):
        calls.append(True)
        return deepcopy(sample)

    monkeypatch.setattr(snapshot_module, "collect", fake_collect)
    monkeypatch.setenv("SP10_CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("SP10_CLOUDFLARE_API_TOKEN", "not-a-real-token")
    output = tmp_path / "evidence"
    monkeypatch.setattr(sys, "argv", [
        "cloudflare_provider_snapshot.py", "--baseline", str(BASELINE),
        "--output-dir", str(output),
    ])
    with pytest.raises(SystemExit) as stopped:
        snapshot_module.main()
    assert stopped.value.code == 2
    assert len(calls) == 2
    report = json.loads((output / "preflight.json").read_text(encoding="utf-8"))
    repeat = json.loads((output / "double-read.json").read_text(encoding="utf-8"))
    assert report["status"] == "BLOCKED"
    assert report["provider_state_stable"] is True
    assert report["double_read"] is True
    assert report["blockers"] == ["historical_deployment_alias_or_unknown"]
    assert repeat == {"before": sample, "after": sample}
    for name in ("double-read.json", "project.json", "deployments.json",
                 "historical.json", "preflight.json"):
        assert "not-a-real-token" not in (output / name).read_text(encoding="utf-8")
