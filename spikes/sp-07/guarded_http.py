"""SP-07 실험용 직접 연결 HTTP 검사기. 운영·외부 URL 입력에는 사용하지 않는다.

DNS 응답 전체의 공인 주소 조건을 검증하고 그 IP에 직접 연결한다.
리다이렉트마다 DNS를 새로 검사하며 매번 정확한 IP로 소켓을 고정한다.
"""

from __future__ import annotations

from dataclasses import dataclass
import http.client
import ipaddress
from pathlib import Path
import socket
import ssl
import sys
import threading
import time
from typing import Callable
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sp-06"))
from normalize_url import normalize_url


MAX_BYTES = 1024 * 1024
MAX_SECONDS = 10
MAX_REDIRECTS = 5
MAX_CONCURRENT = 2
MAX_CONNECT_SECONDS = 3
REDIRECT_STATUS = {301, 302, 303, 307, 308}
Address = tuple[int, str]


class GuardError(Exception):
    """요청 실행을 거부하며 상세 URL·응답 본문은 로그에 담지 않는다."""


@dataclass(frozen=True)
class HopResponse:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class FetchResult:
    final_status: int
    body: bytes
    redirect_count: int
    resolved_hops: int


def validate_url(url: str) -> tuple[str, str, int, str]:
    """요청 경로에 혼동될 권한·스킴·포트와 모호한 호스트를 거부한다."""
    try:
        valid = normalize_url(url)
    except (TypeError, ValueError) as exc:
        raise GuardError("invalid_url") from exc
    parts = urlsplit(valid.navigation_url)
    host = valid.host
    port = 443 if parts.scheme == "https" else 80
    target = parts.path or "/"
    if parts.query:
        target += "?" + parts.query
    return parts.scheme, host, port, target


def validate_addresses(addresses: list[Address]) -> list[Address]:
    """한 DNS 답변에 비공인 주소가 하나라도 섞이면 모두 거부한다."""
    if not addresses:
        raise GuardError("dns_empty")
    checked: list[Address] = []
    for family, address in addresses:
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise GuardError("dns_family_unsupported")
        try:
            candidate = ipaddress.ip_address(address)
        except ValueError as exc:
            raise GuardError("dns_invalid_ip") from exc
        mapped = getattr(candidate, "ipv4_mapped", None)
        effective = mapped or candidate
        if (not effective.is_global or effective.is_multicast
                or effective.is_reserved or effective.is_unspecified):
            raise GuardError("dns_non_global")
        if family == socket.AF_INET and candidate.version != 4:
            raise GuardError("dns_family_mismatch")
        if family == socket.AF_INET6 and candidate.version != 6:
            raise GuardError("dns_family_mismatch")
        checked.append((family, candidate.compressed))
    # IPv4가 통하는 환경에서 IPv6 연결 오류 때문에 불필요하게 실패하지 않도록 우선한다.
    return sorted(set(checked), key=lambda item: (item[0] != socket.AF_INET, item[1]))


def system_resolve(host: str, port: int) -> list[Address]:
    try:
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise GuardError("dns_error") from exc
    return [(item[0], item[4][0]) for item in answers]


def direct_request(
    scheme: str,
    host: str,
    port: int,
    target: str,
    address: Address,
    deadline: float,
    monotonic: Callable[[], float],
) -> HopResponse:
    """검증한 연결 IP에만 접속하며 TLS SNI/호스트 검증은 원래 DNS 이름으로 수행한다."""
    family, ip = address
    connection: http.client.HTTPConnection | None = None
    sock: socket.socket | ssl.SSLSocket | None = None
    try:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise GuardError("deadline_exceeded")
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(min(MAX_CONNECT_SECONDS, remaining))
        endpoint = (ip, port) if family == socket.AF_INET else (ip, port, 0, 0)
        sock.connect(endpoint)
        if scheme == "https":
            context = ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=host)
        connection = http.client.HTTPConnection(host, port)
        connection.sock = sock
        connection.request(
            "GET",
            target,
            headers={
                "Host": host,
                "User-Agent": "codygallery-sp07-owned-fixture/1",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise GuardError("deadline_exceeded")
        sock.settimeout(remaining)
        response = connection.getresponse()
        headers = {key.lower(): value for key, value in response.getheaders()}
        if response.status in REDIRECT_STATUS:
            return HopResponse(response.status, headers, b"")
        length = headers.get("content-length")
        if length is not None:
            try:
                if int(length) > MAX_BYTES:
                    raise GuardError("response_too_large")
            except ValueError as exc:
                raise GuardError("invalid_content_length") from exc
        body = bytearray()
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise GuardError("deadline_exceeded")
            # read1은 버퍼가 부족한 경우에도 전체 64KiB를 기다리지 않는다.
            # 스킴/연결 유형에 따라 반환한 HTTPConnection이 소켓을 소유한다.
            # socket timeout은 가용한 경우 매 반복에 남은 총 시간으로 좁힌다.
            if connection.sock is not None:
                connection.sock.settimeout(remaining)
            chunk = response.read1(min(65536, MAX_BYTES + 1 - len(body)))
            if not chunk:
                break
            body.extend(chunk)
            if len(body) > MAX_BYTES:
                raise GuardError("response_too_large")
        return HopResponse(response.status, headers, bytes(body))
    except GuardError:
        raise
    except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
        code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
        suffix = f"_{code}" if isinstance(code, int) else ""
        raise GuardError("transport_error_" + type(exc).__name__ + suffix) from exc
    finally:
        if connection is not None:
            connection.close()
        elif sock is not None:
            sock.close()


def guarded_fetch(
    url: str,
    *,
    resolve: Callable[[str, int], list[Address]] = system_resolve,
    request: Callable[..., HopResponse] = direct_request,
    monotonic: Callable[[], float] = time.monotonic,
) -> FetchResult:
    """등록 확인 프로토타입: 최대 10초, 리다이렉트 5회, 본문 1MiB."""
    deadline = monotonic() + MAX_SECONDS
    current = url
    for hop in range(MAX_REDIRECTS + 1):
        scheme, host, port, target = validate_url(current)
        if monotonic() >= deadline:
            raise GuardError("deadline_exceeded")
        addresses = validate_addresses(resolve(host, port))
        # 하나의 hop에서 검증한 첫 주소에만 연결. 실패를 비공인 주소로 재시도하지 않는다.
        result = request(scheme, host, port, target, addresses[0], deadline, monotonic)
        if monotonic() > deadline:
            raise GuardError("deadline_exceeded")
        if result.status in REDIRECT_STATUS:
            if hop >= MAX_REDIRECTS:
                raise GuardError("redirect_limit")
            location = result.headers.get("location", "")
            if not location:
                raise GuardError("redirect_missing_location")
            current = urljoin(current, location)
            # 다음 hop에서 다시 URL과 DNS를 검사한다.
            validate_url(current)
            continue
        if len(result.body) > MAX_BYTES:
            raise GuardError("response_too_large")
        return FetchResult(result.status, result.body, hop, hop + 1)
    raise GuardError("redirect_limit")


class ConcurrencyGate:
    """동시 활성 요청을 둘로 제한. 넘치는 요청은 대기시키지 않고 거부한다."""

    def __init__(self) -> None:
        self._slots = threading.BoundedSemaphore(MAX_CONCURRENT)

    def fetch(self, url: str, **options) -> FetchResult:
        if not self._slots.acquire(blocking=False):
            raise GuardError("concurrency_limit")
        try:
            return guarded_fetch(url, **options)
        finally:
            self._slots.release()
