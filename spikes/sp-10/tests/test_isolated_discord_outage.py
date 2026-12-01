"""격리 TCP HTTP 왕복을 사용한 장애·복구 전송 회귀."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from discord_alert import DiscordHTTPResponse
from run_isolated_discord_outage import run


WEBHOOK = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "secretToken" * 6
ACK = b'{"id":"123456789012345678"}'


def test_real_loopback_http_outage_and_recovery_once(tmp_path):
    contents = []

    def accept(request):
        contents.append(json.loads(request.body)["content"])
        return DiscordHTTPResponse(200, ACK)

    report = run(tmp_path / "out", webhook_url=WEBHOOK, transport=accept, now=100)
    assert report["status"] == "PASS"
    assert [case["pass"] for case in report["checks"]] == [True] * 5
    assert [row["samples"][0]["http_status"] for row in report["observations"]] == [
        200, 503, 503, 200, 200,
    ]
    assert len(contents) == 2
    assert "격리 GitHub Runner HTTP 서버 응답 오류" in contents[0]
    assert "격리 GitHub Runner HTTP 서버 복구 확인" in contents[1]
    assert report["actual_product_or_cloud_outage"] == "NOT_RUN"
    assert "secretToken" not in (tmp_path / "out/result.json").read_text(encoding="utf-8")


def test_no_false_recovery_if_discord_incident_ack_fails(tmp_path):
    contents = []

    def reject(request):
        contents.append(request)
        return DiscordHTTPResponse(503, b"")

    report = run(tmp_path / "failed", webhook_url=WEBHOOK, transport=reject, now=100)
    assert report["status"] == "FAIL"
    assert [check["case"] for check in report["checks"]] == ["healthy", "incident"]
    assert len(contents) == 1


def test_workflow_read_only_no_cloud_mutation():
    workflow = Path(__file__).resolve().parents[3] / ".github/workflows/sp10-discord-http-outage.yml"
    source = workflow.read_text(encoding="utf-8")
    assert "  workflow_dispatch:" in source and "  schedule:" not in source
    assert "permissions:\n  contents: read" in source
    assert "if: github.ref == 'refs/heads/main'" in source
    assert "secrets.DISCORD_WEBHOOK_URL" in source
    assert "run_isolated_discord_outage.py" in source
    assert "wrangler" not in source and "aws " not in source
