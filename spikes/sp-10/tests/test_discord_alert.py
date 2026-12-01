"""SP-10 10-D Discord 계약 검증. 모든 전송은 가짜 transport 또는 로컬 스텁이다."""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from discord_alert import (
    DiscordDeliveryResult, DiscordHTTPResponse, DiscordRequest,
    deliver_claim, https_transport, send_discord_alert, validate_webhook_url,
)
from durable_alert_journal import DurableAlertJournal


WEBHOOK = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "secretToken" * 6
ACK = b'{"id":"123456789012345678","channel_id":"987654321098765432"}'


def response(status, body=b"", headers=None):
    return DiscordHTTPResponse(status, body, headers or {})


def test_missing_configuration_and_transport_prevent_network_and_ack():
    calls = []
    fake = lambda request: calls.append(request) or response(200, ACK)

    missing = send_discord_alert("합성 장애", transport=fake)
    empty = send_discord_alert("합성 장애", webhook_url="", transport=fake)
    no_transport = send_discord_alert("합성 장애", webhook_url=WEBHOOK)

    assert (missing.reason, empty.reason, no_transport.reason) == (
        "webhook_not_configured", "webhook_not_configured", "transport_not_configured",
    )
    assert not any(x.acknowledged for x in (missing, empty, no_transport))
    assert calls == []


@pytest.mark.parametrize("url", [
    "http://discord.com/api/webhooks/" + "1" * 18 + "/" + "t" * 20,
    "https://discord.com.evil.test/api/webhooks/" + "1" * 18 + "/" + "t" * 20,
    "https://discordapp.com/api/webhooks/" + "1" * 18 + "/" + "t" * 20,
    "https://user@discord.com/api/webhooks/" + "1" * 18 + "/" + "t" * 20,
    "https://discord.com:444/api/webhooks/" + "1" * 18 + "/" + "t" * 20,
    WEBHOOK + "?wait=false",
    WEBHOOK + "#fragment",
    WEBHOOK + "/extra",
    " " + WEBHOOK,
    "https://discord.com/other/path",
    "https://discord.com/api/webhooks/123/short",
])
def test_host_protocol_path_and_redirect_parameter_are_fail_closed(url):
    calls = []
    with pytest.raises(ValueError, match="^discord_webhook_url_invalid$") as error:
        send_discord_alert("합성 장애", webhook_url=url,
                           transport=lambda request: calls.append(request))
    assert calls == []
    assert "secretToken" not in repr(error.value)


@pytest.mark.parametrize("content,timeout,reason", [
    ("", 5, "discord_content_invalid"),
    ("  ", 5, "discord_content_invalid"),
    ("x" * 2001, 5, "discord_content_invalid"),
    ("합성", 0, "discord_timeout_invalid"),
    ("합성", 11, "discord_timeout_invalid"),
    ("합성", True, "discord_timeout_invalid"),
    ("합성", float("nan"), "discord_timeout_invalid"),
])
def test_invalid_content_or_timeout_never_calls_transport(content, timeout, reason):
    calls = []
    with pytest.raises(ValueError, match="^" + reason + "$"):
        send_discord_alert(content, webhook_url=WEBHOOK,
                           transport=lambda request: calls.append(request),
                           timeout_seconds=timeout)
    assert calls == []


def test_json_payload_disables_mentions_and_only_valid_message_id_is_ack():
    requests = []

    def fake(request):
        requests.append(request)
        return response(200, ACK)

    result = send_discord_alert("@everyone 합성 장애", webhook_url=WEBHOOK,
                                transport=fake, timeout_seconds=3)
    assert result == DiscordDeliveryResult(
        True, False, "message_acknowledged", 200, "123456789012345678",
    )
    assert len(requests) == 1
    assert requests[0].timeout_seconds == 3
    assert json.loads(requests[0].body) == {
        "content": "@everyone 합성 장애", "allowed_mentions": {"parse": []},
    }
    assert "secretToken" not in repr(requests[0])
    assert "secretToken" not in repr(result)


@pytest.mark.parametrize("status,body,reason,retryable", [
    (200, b'{}', "ack_invalid", True),
    (200, b'{"id":"not-an-id"}', "ack_invalid", True),
    (200, b'not-json', "ack_invalid", True),
    (200, b"x" * 65537, "ack_invalid", True),
    (204, b"", "ack_not_received", True),
    (301, b"", "redirect_rejected", False),
    (302, b"", "redirect_rejected", False),
    (400, b"", "ack_not_received", False),
    (401, b"", "ack_not_received", False),
    (403, b"", "ack_not_received", False),
    (404, b"", "ack_not_received", False),
    (408, b"", "ack_not_received", True),
    (500, b"", "server_error", True),
    (503, b"", "server_error", True),
])
def test_http_status_and_malformed_ack_never_mark_success(status, body, reason, retryable):
    result = send_discord_alert("합성 장애", webhook_url=WEBHOOK,
                                transport=lambda _: response(status, body))
    assert not result.acknowledged
    assert result.retryable is retryable
    assert result.reason == reason and result.http_status == status


@pytest.mark.parametrize("retry_header,expected", [
    ("1.25", 1.25), ("0", 0.0), ("-1", None),
    ("nan", None), ("9999999", None), ("secretToken", None),
])
def test_rate_limit_does_not_auto_retry_or_expose_server_body(retry_header, expected):
    calls = []

    def fake(request):
        calls.append(request)
        return response(429, b"webhook secretToken leaked", {"retry-after": retry_header})

    result = send_discord_alert("합성 장애", webhook_url=WEBHOOK, transport=fake)
    assert len(calls) == 1
    assert result.reason == "rate_limited" and result.retryable
    assert not result.acknowledged and result.http_status == 429
    assert result.retry_after_seconds == expected
    assert "secretToken" not in repr(result)


def test_transport_exception_is_sanitized_and_not_retried_immediately():
    calls = []

    def fake(_):
        calls.append(1)
        raise TimeoutError("timeout https://discord.com/secretToken")

    result = send_discord_alert("합성 장애", webhook_url=WEBHOOK, transport=fake)
    assert len(calls) == 1
    assert result.reason == "transport_failed" and result.retryable
    assert not result.acknowledged
    assert "secretToken" not in repr(result)


def test_https_transport_uses_tls_post_wait_ack_and_never_follows_redirect(monkeypatch):
    events = []

    class StubResponse:
        status = 302

        def read(self, size):
            events.append(("read", size))
            return b""

        def getheader(self, header):
            return "" if header == "Retry-After" else None

    class StubConnection:
        def __init__(self, host, port, timeout):
            events.append(("connect", host, port, timeout))

        def request(self, method, path, body, headers):
            events.append(("request", method, path, json.loads(body), headers))

        def getresponse(self):
            events.append(("response",))
            return StubResponse()

        def close(self):
            events.append(("close",))

    monkeypatch.setattr("discord_alert.http.client.HTTPSConnection", StubConnection)
    result = send_discord_alert("합성 장애", webhook_url=WEBHOOK,
                                transport=https_transport, timeout_seconds=4)
    assert result.reason == "redirect_rejected" and not result.acknowledged
    assert events[0] == ("connect", "discord.com", 443, 4.0)
    assert events[1][1:3] == (
        "POST", "/api/webhooks/" + "1" * 18 + "/" + "secretToken" * 6 + "?wait=true",
    )
    assert events[1][3] == {"content": "합성 장애", "allowed_mentions": {"parse": []}}
    assert events[1][4]["Content-Type"] == "application/json"
    assert [event[0] for event in events] == [
        "connect", "request", "response", "read", "close",
    ]


def test_durable_delivery_succeeds_only_after_ack_and_failure_is_retried(tmp_path):
    journal = DurableAlertJournal(tmp_path / "discord.sqlite3", retry_seconds=60)
    first = journal.observe("backend_down", "synthetic-discord", 100)
    denied = deliver_claim(
        journal, first["event_id"], first["claim_id"], 100, "합성 장애",
        webhook_url=WEBHOOK,
        transport=lambda _: response(429, b"", {"Retry-After": "5"}),
    )
    assert denied.reason == "rate_limited" and not denied.acknowledged
    assert journal.observe("backend_down", "synthetic-discord", 159)["reason"] == "retry_backoff"

    claimed = journal.observe("backend_down", "synthetic-discord", 160)
    accepted = deliver_claim(
        journal, claimed["event_id"], claimed["claim_id"], 160, "합성 장애",
        webhook_url=WEBHOOK, transport=lambda _: response(200, ACK),
    )
    assert accepted.acknowledged
    assert journal.observe("backend_down", "synthetic-discord", 161)["reason"] == "deduplicated"
    assert [entry["action"] for entry in journal.history() if entry["action"].startswith("delivery_")] == [
        "delivery_failed", "delivery_succeeded",
    ]


def test_rate_limit_retry_after_is_persisted_in_sqlite(tmp_path):
    path = tmp_path / "rate-limit.sqlite3"
    journal = DurableAlertJournal(path, retry_seconds=60)
    first = journal.observe("backend_down", "rate-limit", 100)
    denied = deliver_claim(
        journal, first["event_id"], first["claim_id"], 100, "합성 장애",
        webhook_url=WEBHOOK,
        transport=lambda _: response(429, b"", {"Retry-After": "180.2"}),
    )
    assert denied.retry_after_seconds == 180.2
    restarted = DurableAlertJournal(path, retry_seconds=60)
    assert restarted.observe("backend_down", "rate-limit", 280)["reason"] == "retry_backoff"
    claim = restarted.observe("backend_down", "rate-limit", 281)
    assert claim["notify"] and claim["reason"] == "retry_due"


def test_invalid_retry_after_override_is_rejected_before_sqlite_write(tmp_path):
    journal = DurableAlertJournal(tmp_path / "invalid-retry.sqlite3")
    first = journal.observe("backend_down", "invalid-retry", 100)
    with pytest.raises(ValueError, match="alert_delivery_invalid"):
        journal.delivery(first["event_id"], first["claim_id"], False, 100,
                         retry_after_seconds=float("nan"))
    assert not any(row["action"].startswith("delivery_") for row in journal.history())


def test_unconfigured_sender_records_failure_but_not_success(tmp_path):
    journal = DurableAlertJournal(tmp_path / "not-configured.sqlite3")
    claim = journal.observe("backend_down", "unconfigured", 100)
    result = deliver_claim(journal, claim["event_id"], claim["claim_id"], 100,
                           "합성 장애")
    assert result.reason == "webhook_not_configured"
    assert [entry["action"] for entry in journal.history()] == [
        "observed", "claimed", "delivery_failed",
    ]


def test_invalid_claim_is_rejected_before_transport(tmp_path):
    journal = DurableAlertJournal(tmp_path / "bad-claim.sqlite3")
    attempts = []
    with pytest.raises(ValueError, match="^discord_claim_invalid$"):
        deliver_claim(journal, "bad", "bad", 100, "합성 장애",
                      webhook_url=WEBHOOK, transport=lambda req: attempts.append(req))
    assert not attempts and journal.history() == []


def test_expired_claim_cannot_record_success_even_with_fake_ack(tmp_path):
    journal = DurableAlertJournal(tmp_path / "expired.sqlite3", lease_seconds=5)
    claim = journal.observe("backend_down", "expired", 100)
    with pytest.raises(ValueError, match="alert_claim_stale"):
        deliver_claim(journal, claim["event_id"], claim["claim_id"], 105,
                      "합성 장애", webhook_url=WEBHOOK,
                      transport=lambda _: response(200, ACK))
    assert not any(row["action"] == "delivery_succeeded" for row in journal.history())
