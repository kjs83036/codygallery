"""SP-10 10-D Discord 경보 전송 계약. 실제 송신은 명시적 transport 주입이 필요하다."""

from __future__ import annotations

from dataclasses import dataclass, field
import http.client
import json
import math
import re
from typing import Callable, Mapping, TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from durable_alert_journal import DurableAlertJournal


_ALLOWED_HOSTS = frozenset({"discord.com"})
_WEBHOOK_PATH = re.compile(r"/api/webhooks/[0-9]{15,25}/[A-Za-z0-9_-]{20,}")
_MESSAGE_ID = re.compile(r"[0-9]{15,25}")
_MAX_RESPONSE_BYTES = 65536


@dataclass(frozen=True)
class DiscordRequest:
    """URL과 메시지 본문은 진단 출력에서 숨긴다."""

    webhook_url: str = field(repr=False)
    body: bytes = field(repr=False)
    timeout_seconds: float


@dataclass(frozen=True)
class DiscordHTTPResponse:
    status: int
    body: bytes = field(repr=False)
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class DiscordDeliveryResult:
    acknowledged: bool
    retryable: bool
    reason: str
    http_status: int | None = None
    message_id: str | None = None
    retry_after_seconds: float | None = None


DiscordTransport = Callable[[DiscordRequest], DiscordHTTPResponse]


def validate_webhook_url(webhook_url: str) -> None:
    """HTTPS Discord 공식 호스트·경로만 허용하며 진단에 URL을 포함하지 않는다."""

    if type(webhook_url) is not str or not webhook_url or webhook_url != webhook_url.strip():
        raise ValueError("discord_webhook_url_invalid")
    try:
        parsed = urlsplit(webhook_url)
        valid = (
            parsed.scheme == "https"
            and parsed.hostname in _ALLOWED_HOSTS
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.query
            and not parsed.fragment
            and _WEBHOOK_PATH.fullmatch(parsed.path) is not None
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("discord_webhook_url_invalid")


def https_transport(request: DiscordRequest) -> DiscordHTTPResponse:
    """표준 TLS POST. 3xx를 따라가지 않으며 호출자가 명시적으로 주입할 때만 사용한다."""

    validate_webhook_url(request.webhook_url)
    parsed = urlsplit(request.webhook_url)
    connection = http.client.HTTPSConnection(
        parsed.hostname, port=parsed.port or 443, timeout=request.timeout_seconds,
    )
    try:
        connection.request(
            "POST", parsed.path + "?wait=true", body=request.body,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        response = connection.getresponse()
        return DiscordHTTPResponse(
            status=response.status,
            body=response.read(_MAX_RESPONSE_BYTES + 1),
            headers={"Retry-After": response.getheader("Retry-After") or ""},
        )
    finally:
        connection.close()


def _retry_after(headers: Mapping[str, str]) -> float | None:
    try:
        raw = next((value for key, value in headers.items()
                    if key.lower() == "retry-after"), None)
        value = float(raw)
    except (StopIteration, TypeError, ValueError, AttributeError):
        return None
    return value if math.isfinite(value) and 0 <= value <= 3600 else None


def send_discord_alert(
    content: str, *, webhook_url: str | None = None,
    transport: DiscordTransport | None = None, timeout_seconds: float = 5.0,
) -> DiscordDeliveryResult:
    """Discord `wait=true`의 HTTP 200 + 메시지 ID만 실제 수신 ACK로 인정한다.

    반환값에는 webhook URL, 토큰, 원격 응답 본문, 예외 문자열을 넣지 않는다.
    429/5xx도 자동 재전송하지 않고 durable journal의 다음 재시도에 맡긴다.
    """

    if type(content) is not str or not content.strip() or len(content) > 2000:
        raise ValueError("discord_content_invalid")
    if (type(timeout_seconds) not in (int, float)
            or not math.isfinite(timeout_seconds)
            or not 0 < timeout_seconds <= 10):
        raise ValueError("discord_timeout_invalid")

    if webhook_url is None or webhook_url == "":
        return DiscordDeliveryResult(False, False, "webhook_not_configured")
    validate_webhook_url(webhook_url)
    if transport is None:
        return DiscordDeliveryResult(False, False, "transport_not_configured")

    payload = json.dumps(
        {"content": content, "allowed_mentions": {"parse": []}},
        ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")
    try:
        response = transport(DiscordRequest(webhook_url, payload, float(timeout_seconds)))
    except Exception:
        # 일부 HTTP 예외 문자열에 webhook URL(토큰)이 포함될 수 있다.
        return DiscordDeliveryResult(False, True, "transport_failed")

    if not isinstance(response, DiscordHTTPResponse) or type(response.status) is not int:
        return DiscordDeliveryResult(False, True, "transport_invalid_response")
    status = response.status
    if status == 429:
        return DiscordDeliveryResult(
            False, True, "rate_limited", http_status=status,
            retry_after_seconds=_retry_after(response.headers),
        )
    if 300 <= status < 400:
        return DiscordDeliveryResult(False, False, "redirect_rejected", http_status=status)
    if status >= 500:
        return DiscordDeliveryResult(False, True, "server_error", http_status=status)
    if status != 200:
        return DiscordDeliveryResult(
            False, status in (204, 408, 425), "ack_not_received", http_status=status,
        )

    try:
        if not isinstance(response.body, bytes) or len(response.body) > _MAX_RESPONSE_BYTES:
            raise ValueError
        message = json.loads(response.body)
        message_id = message.get("id") if isinstance(message, dict) else None
    except (ValueError, UnicodeDecodeError, TypeError):
        message_id = None
    if type(message_id) is str and _MESSAGE_ID.fullmatch(message_id):
        return DiscordDeliveryResult(True, False, "message_acknowledged", status, message_id)
    return DiscordDeliveryResult(False, True, "ack_invalid", http_status=status)


def deliver_claim(
    journal: DurableAlertJournal, event_id: str, claim_id: str, now: int, content: str,
    *, webhook_url: str | None = None, transport: DiscordTransport | None = None,
    timeout_seconds: float = 5.0,
) -> DiscordDeliveryResult:
    """현재 claim에 전송 결과를 반영한다. 원장은 유효한 ACK에만 성공을 기록한다.

    외부 POST 후 프로세스가 중단되면 재시도 시 중복 수신할 수 있다.
    """

    if (type(event_id) is not str or re.fullmatch(r"[0-9a-f]{64}", event_id) is None
            or type(claim_id) is not str or re.fullmatch(r"[0-9a-f]{32}", claim_id) is None
            or type(now) is not int or now < 0):
        raise ValueError("discord_claim_invalid")
    result = send_discord_alert(
        content, webhook_url=webhook_url, transport=transport,
        timeout_seconds=timeout_seconds,
    )
    journal.delivery(
        event_id, claim_id, result.acknowledged, now,
        retry_after_seconds=result.retry_after_seconds,
    )
    return result
