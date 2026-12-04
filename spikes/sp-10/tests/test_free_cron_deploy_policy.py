"""GitHub 배포 승인이 D-002 무과금/D-011 개발 PC 배제 게이트를 지키는지 확인."""

import json
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "spikes/sp-10"))

from verify_free_cron_config import CONFIG, check_config  # noqa: E402


def test_free_candidate_config_is_exact():
    check_config(json.loads(CONFIG.read_text(encoding="utf-8")))


@pytest.mark.parametrize("change", [
    {"name": "cg-sp04-do-gate-1201"},
    {"workers_dev": True},
    {"preview_urls": True},
    {"triggers": {"crons": ["* * * * *", "17,47 * * * *"]}},
    {"triggers": {"crons": ["17,47 * * * *"], "other": []}},
    {"routes": ["example.com/*"]},
    {"r2_buckets": []},
    {"define": {"SP10_MONITOR_ADMIN_SECRET": "synthetic"}},
    {"exports": {"AlarmState": {"type": "durable-object", "storage": "legacy-kv"}}},
])
def test_unsafe_deployment_variants_are_rejected(change):
    base = json.loads(CONFIG.read_text(encoding="utf-8"))
    base.update(change)
    with pytest.raises(ValueError):
        check_config(base)


def test_deployment_is_manual_only_and_reuses_approved_secret_scope():
    source = (ROOT / ".github/workflows/sp10-cron-free-deploy.yml").read_text(encoding="utf-8")
    assert "  workflow_dispatch:" in source
    assert "  push:" not in source and "  schedule:" not in source
    assert "needs: preflight" in source
    assert "if: github.ref == 'refs/heads/main'" in source
    assert "name: sp10-pages-probe" in source
    assert "SP10_CLOUDFLARE_WORKERS_API_TOKEN" in source
    assert "SP10_CLOUDFLARE_API_TOKEN" not in source
    assert "SP10_CLOUDFLARE_ACCOUNT_ID" in source
    assert "secrets.DISCORD_WEBHOOK_URL" in source
    assert source.count("secrets.SP10_MONITOR_ADMIN_SECRET") == 2
    assert '[[ "$SP10_MONITOR_ADMIN_SECRET" =~ ^[A-Za-z0-9_-]{43,128}$ ]]' in source
    assert "            SP10_MONITOR_ADMIN_SECRET\n" in source
    assert "cloudflare/wrangler-action@v4" in source
    assert "workingDirectory: spikes/sp-10/cron-worker" in source
    assert "verify_pages_ci.py check-run" in source
    assert "verify_pages_ci.py current-main" in source
    assert "python spikes/sp-10/verify_worker_token.py" in source
    assert "quiet: false" in source
    assert 'wranglerVersion: "4.170.0"' in source
    assert "command: deploy --config wrangler.jsonc" in source
    assert "persist-credentials: false" in source
    assert "contents: write" not in source
