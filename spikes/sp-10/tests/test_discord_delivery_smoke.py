"""외부 통신 없이 수동 웹훅 테스트의 ACK·중복·실패 경계를 검증한다."""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from discord_alert import DiscordHTTPResponse
from run_discord_delivery_smoke import run


WEBHOOK = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "secretToken" * 6
ACK = b'{"id":"123456789012345678"}'
WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/sp10-discord-webhook-smoke.yml"


def test_ack_twice_with_separate_events_and_sqlite_restart_dedup(tmp_path):
    bodies = []

    def fake(request):
        bodies.append(json.loads(request.body))
        return DiscordHTTPResponse(200, ACK)

    output = tmp_path / "delivery"
    result = run(output, webhook_url=WEBHOOK, run_id="12345", transport=fake, now=100)

    assert result["status"] == "PASS"
    assert result["synthetic_incident_only"]
    assert result["incident_acknowledged"] and result["recovery_acknowledged"]
    assert result["incident_deduplicated_after_reopen"]
    assert result["recovery_deduplicated_after_reopen"]
    assert result["real_cloud_app_off"] == "NOT_RUN"
    assert result["cross_workflow_run_deduplication"] == "NOT_RUN"
    assert len(bodies) == 2
    assert all(body["allowed_mentions"] == {"parse": []} for body in bodies)
    assert all("실제 서비스 장애 없음" in body["content"] for body in bodies)
    assert "가상 장애" in bodies[0]["content"]
    assert "가상 복구" in bodies[1]["content"]
    assert "secretToken" not in (output / "result.json").read_text(encoding="utf-8")
    assert not (output / "result.json").read_text(encoding="utf-8").count("123456789012345678")


@pytest.mark.parametrize("status,body", [
    (429, b""), (500, b""), (200, b"{}"),
])
def test_no_recovery_message_without_genuine_incident_ack(tmp_path, status, body):
    calls = []

    def fake(request):
        calls.append(1)
        return DiscordHTTPResponse(status, body)

    result = run(tmp_path / "failed", webhook_url=WEBHOOK, run_id="42",
                 transport=fake, now=100)
    assert result["status"] == "FAIL"
    assert not result["incident_acknowledged"]
    assert not result["recovery_acknowledged"]
    assert result["recovery_reason"] == "not_sent"
    assert len(calls) == 1


def test_failed_recovery_does_not_claim_success(tmp_path):
    calls = []

    def fake(request):
        calls.append(1)
        return DiscordHTTPResponse(200, ACK) if len(calls) == 1 else DiscordHTTPResponse(503, b"")

    result = run(tmp_path / "recovery", webhook_url=WEBHOOK, run_id="48",
                 transport=fake, now=100)
    assert result["incident_acknowledged"] and result["incident_deduplicated_after_reopen"]
    assert not result["recovery_acknowledged"] and not result["recovery_deduplicated_after_reopen"]
    assert result["recovery_http_status"] == 503
    assert result["status"] == "FAIL"
    assert len(calls) == 2


@pytest.mark.parametrize("url,run_id", [
    ("", "123"), ("https://example.com/secret", "123"), (WEBHOOK, "bad"),
    (WEBHOOK, "1" * 21),
])
def test_invalid_parameters_cannot_send_or_create_artifacts(tmp_path, url, run_id):
    calls = []
    with pytest.raises(ValueError):
        run(tmp_path / "invalid", webhook_url=url, run_id=run_id,
            transport=lambda request: calls.append(request), now=100)
    assert not calls
    assert not (tmp_path / "invalid").exists()


def test_existing_output_is_never_overwritten(tmp_path):
    output = tmp_path / "old"
    output.mkdir()
    (output / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError, match="discord_smoke_output_exists"):
        run(output, webhook_url=WEBHOOK, run_id="1",
            transport=lambda _: DiscordHTTPResponse(200, ACK), now=100)
    assert (output / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_workflow_is_manual_readonly_main_only_and_masks_secret():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "  workflow_dispatch:" in source
    assert "  schedule:" not in source
    assert "permissions:\n  contents: read" in source
    assert "if: github.ref == 'refs/heads/main'" in source
    assert "persist-credentials: false" in source
    assert "DISCORD_WEBHOOK_URL: ${{ secrets.DISCORD_WEBHOOK_URL }}" in source
    assert "run_discord_delivery_smoke.py" in source
    assert "--send" in source
    assert "sp10-discord-smoke/result.json" in source
    for forbidden in ("echo $DISCORD_WEBHOOK_URL", "contents: write", "wrangler deploy", "aws deploy"):
        assert forbidden not in source
