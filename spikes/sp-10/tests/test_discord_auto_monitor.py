"""비밀값 없는 합성 응답으로 예약 감지·ACK·복구·실행 간 중복 상태 검증."""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from discord_alert import DiscordHTTPResponse
from run_discord_auto_monitor import run


WEBHOOK = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "secretToken" * 6
ACK = b'{"id":"123456789012345678"}'
WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/sp10-discord-monitor-auto.yml"


def probe_for(values):
    iterator = iter(values)

    def fake(url, digest, timeout):
        value = next(iterator)
        return {
            "healthy": value, "status": 200 if value else 503,
            "reason": "ok" if value else "http_status",
        }

    return fake


def execute(tmp_path, name, samples, now, transport, webhook_url=WEBHOOK):
    return run(
        tmp_path / "state", tmp_path / name,
        webhook_url=webhook_url, transport=transport,
        probe=probe_for(samples), now=now, sleep=lambda _: None,
    )


def test_healthy_probes_never_send_or_create_false_recovery(tmp_path):
    sends = []
    healthy = execute(tmp_path, "first", [True, True], 100,
                      lambda req: sends.append(req))
    again = execute(tmp_path, "next", [True, True], 200,
                    lambda req: sends.append(req))
    assert healthy["status"] == "PASS" == again["status"]
    assert healthy["transition"] == "healthy" == again["transition"]
    assert sends == []
    assert "secretToken" not in (tmp_path / "first/result.json").read_text(encoding="utf-8")


def test_confirmed_incident_deduplicates_between_runs_then_recovers(tmp_path):
    bodies = []

    def accept(req):
        bodies.append(json.loads(req.body)["content"])
        return DiscordHTTPResponse(200, ACK)

    healthy = execute(tmp_path, "first", [True, True], 100, accept)
    incident = execute(tmp_path, "down", [False, False], 130, accept)
    repeat = execute(tmp_path, "repeat", [False, False], 160, accept)
    recovered = execute(tmp_path, "recovered", [True, True], 190, accept)
    stable = execute(tmp_path, "stable", [True, True], 4000, accept)

    assert healthy["transition"] == "healthy"
    assert incident["status"] == "FAIL"
    assert incident["transition"] == "incident" and incident["discord_delivery"] == "ACK"
    assert repeat["discord_delivery"] == "DEDUPLICATED"
    assert repeat["dedup_reason"] == "deduplicated"
    assert recovered["status"] == "PASS" and recovered["discord_delivery"] == "ACK"
    assert recovered["transition"] == "recovered"
    assert stable["transition"] == "healthy" and stable["discord_delivery"] == "NOT_SENT"
    assert len(bodies) == 2
    assert "합성 Pages 응답 오류" in bodies[0] and "합성 Pages 복구 확인" in bodies[1]
    assert all("실제 제품" in body for body in bodies)


def test_failed_delivery_retries_after_backoff_and_then_deduplicates(tmp_path):
    attempts = []

    def transport(req):
        attempts.append(req)
        return DiscordHTTPResponse(429, b"", {"Retry-After": "180"}) if len(attempts) == 1 else DiscordHTTPResponse(200, ACK)

    initial = execute(tmp_path, "down", [False, False], 100, transport)
    backoff = execute(tmp_path, "waiting", [False, False], 279, transport)
    retry = execute(tmp_path, "retry", [False, False], 280, transport)
    duplicate = execute(tmp_path, "duplicate", [False, False], 281, transport)
    assert initial["discord_delivery"] == "rate_limited"
    assert backoff["discord_delivery"] == "DEDUPLICATED"
    assert backoff["dedup_reason"] == "retry_backoff"
    assert retry["discord_delivery"] == "ACK"
    assert duplicate["discord_delivery"] == "DEDUPLICATED"
    assert len(attempts) == 2


def test_recovery_failure_is_retried_without_prior_incident_reopened(tmp_path):
    contents = []

    def transport(req):
        body = json.loads(req.body)["content"]
        contents.append(body)
        if "복구" in body and contents.count(body) == 1:
            return DiscordHTTPResponse(503, b"")
        return DiscordHTTPResponse(200, ACK)

    execute(tmp_path, "down", [False, False], 100, transport)
    failed = execute(tmp_path, "up", [True, True], 130, transport)
    waiting = execute(tmp_path, "wait", [True, True], 150, transport)
    successful = execute(tmp_path, "again", [True, True], 190, transport)
    no_more = execute(tmp_path, "stable", [True, True], 4000, transport)
    assert failed["transition"] == "recovered" and failed["discord_delivery"] == "server_error"
    assert failed["status"] == "FAIL"
    assert waiting["transition"] == "recovery_retry" and waiting["discord_delivery"] == "NOT_SENT"
    assert successful["transition"] == "recovery_retry" and successful["discord_delivery"] == "ACK"
    assert no_more["transition"] == "healthy"
    assert len(contents) == 3


def test_partial_or_inconsistent_observations_do_not_send(tmp_path):
    sends = []
    result = execute(tmp_path, "mixed", [True, False], 100, lambda req: sends.append(req))
    assert result["transition"] == "inconclusive"
    assert result["status"] == "FAIL"
    assert sends == []
    assert result["discord_delivery"] == "NOT_SENT"


def test_new_incident_after_recovery_can_alert_again(tmp_path):
    sends = []

    def transport(req):
        sends.append(req)
        return DiscordHTTPResponse(200, ACK)

    execute(tmp_path, "down1", [False, False], 100, transport)
    execute(tmp_path, "up1", [True, True], 130, transport)
    again = execute(tmp_path, "down2", [False, False], 160, transport)
    recovered = execute(tmp_path, "up2", [True, True], 190, transport)
    assert again["discord_delivery"] == "ACK"
    assert recovered["discord_delivery"] == "ACK"
    assert len(sends) == 4


@pytest.mark.parametrize("url", ["", "https://example.com/invalid"])
def test_missing_or_invalid_secret_stops_before_network(tmp_path, url):
    calls = []
    with pytest.raises(ValueError, match="discord_webhook_url_invalid"):
        execute(tmp_path, "bad", [False, False], 100,
                lambda req: calls.append(req), webhook_url=url)
    assert not calls and not (tmp_path / "state").exists()


def test_invalid_fixture_rejects_without_sending(tmp_path):
    fixture = tmp_path / "wrong.html"
    fixture.write_bytes(b"changed")
    calls = []
    with pytest.raises(ValueError, match="auto_monitor_fixture_digest_invalid"):
        run(tmp_path / "state", tmp_path / "result", webhook_url=WEBHOOK,
            transport=lambda req: calls.append(req), fixture_path=fixture,
            now=100, sleep=lambda _: None)
    assert not calls and not (tmp_path / "state").exists()


def test_cache_loss_fails_before_probe_and_does_not_reopen_incident(tmp_path):
    probes = []
    sends = []
    with pytest.raises(ValueError, match="auto_monitor_previous_state_missing"):
        run(
            tmp_path / "restored", tmp_path / "out",
            webhook_url=WEBHOOK, transport=lambda req: sends.append(req),
            probe=lambda *args, **kwargs: probes.append(True),
            now=100, require_prior_state=True,
        )
    assert not probes and not sends
    assert not (tmp_path / "restored").exists()
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("contents", [b"invalid sqlite file", b""])
def test_corrupt_or_uninitialized_cache_fails_closed(tmp_path, contents):
    directory = tmp_path / "restored"
    directory.mkdir()
    database = directory / "alerts.sqlite3"
    database.write_bytes(contents)
    sends = []
    with pytest.raises(ValueError, match="auto_monitor_previous_state_invalid"):
        run(
            directory, tmp_path / "out", webhook_url=WEBHOOK,
            transport=lambda req: sends.append(req),
            probe=probe_for([True, True]), now=100,
            require_prior_state=True, sleep=lambda _: None,
        )
    assert not sends and not (tmp_path / "out").exists()
    assert database.read_bytes() == contents


def test_restored_cache_preserves_incident_state_and_recovery_ack(tmp_path):
    sends = []

    def accept(req):
        sends.append(req)
        return DiscordHTTPResponse(200, ACK)

    initial = execute(tmp_path, "down", [False, False], 100, accept)
    assert initial["discord_delivery"] == "ACK"
    recovery = run(
        tmp_path / "state", tmp_path / "recovery",
        webhook_url=WEBHOOK, transport=accept,
        probe=probe_for([True, True]), now=140, sleep=lambda _: None,
        require_prior_state=True,
    )
    assert recovery["status"] == "PASS"
    assert recovery["transition"] == "recovered"
    assert recovery["discord_delivery"] == "ACK"
    assert recovery["prior_state_required"] and recovery["prior_state_validated"]
    assert len(sends) == 2


def test_workflow_scope_schedule_secret_cache_and_no_deploy():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "  workflow_dispatch:" in source and "  schedule:" in source
    assert "13,43 * * * *" in source
    assert "permissions:\n  contents: read" in source
    assert "if: github.ref == 'refs/heads/main'" in source
    assert "cancel-in-progress: false" in source
    assert "actions/cache/restore@v4" in source and "actions/cache/save@v4" in source
    assert "restore-keys:" in source
    assert "if: always()" in source
    assert "DISCORD_WEBHOOK_URL: ${{ secrets.DISCORD_WEBHOOK_URL }}" in source
    assert "run_discord_auto_monitor.py" in source
    assert "--require-prior-state" in source
    assert "persist-credentials: false" in source
    assert "contents: write" not in source
    assert "wrangler deploy" not in source and "aws deploy" not in source
