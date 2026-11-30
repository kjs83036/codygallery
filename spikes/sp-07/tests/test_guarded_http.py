"""SP-07 연결 고정·DNS/redirect·자원 제한의 독립 합성 회귀."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guarded_http import (
    ConcurrencyGate, FetchResult, GuardError, HopResponse, MAX_BYTES,
    guarded_fetch, validate_addresses, validate_url,
)

SITE = "https://fixture.example.invalid/ok"
PUBLIC = [(socket.AF_INET, "1.1.1.1")]


def resolve_public(host, port):
    return PUBLIC


def ok_response(*args):
    return HopResponse(200, {"content-type": "text/plain"}, b"safe")


@pytest.mark.parametrize("ip,family", [
    ("127.0.0.1", socket.AF_INET),
    ("10.0.0.2", socket.AF_INET),
    ("172.16.0.1", socket.AF_INET),
    ("192.168.0.1", socket.AF_INET),
    ("169.254.169.254", socket.AF_INET),
    ("100.64.0.1", socket.AF_INET),
    ("0.0.0.0", socket.AF_INET),
    ("224.0.0.1", socket.AF_INET),
    ("255.255.255.255", socket.AF_INET),
    ("::1", socket.AF_INET6),
    ("fe80::1", socket.AF_INET6),
    ("fc00::123", socket.AF_INET6),
    ("::ffff:127.0.0.1", socket.AF_INET6),
    ("::ffff:169.254.169.254", socket.AF_INET6),
    ("2001:db8::1", socket.AF_INET6),
])
def test_non_global_dns_answers_rejected(ip, family):
    with pytest.raises(GuardError, match="dns_non_global"):
        validate_addresses([(family, ip)])


@pytest.mark.parametrize("address", [
    [], [(socket.AF_INET, "1.1.1.1"), (socket.AF_INET, "10.0.0.1")],
    [(socket.AF_INET6, "::1"), (socket.AF_INET, "8.8.8.8")],
])
def test_empty_or_mixed_dns_fail_closed(address):
    with pytest.raises(GuardError):
        validate_addresses(address)


def test_public_ipv4_ipv6_are_accepted():
    values = validate_addresses([(socket.AF_INET6, "2606:4700:4700::1111"),
                                 (socket.AF_INET, "1.1.1.1")])
    assert values[0] == (socket.AF_INET, "1.1.1.1")
    assert len(values) == 2


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "https://169.254.169.254/latest/",
    "https://user:password@example.invalid/", "file:///etc/passwd",
    "http://fixture.example.invalid:8080/", "http://localhost/",
    "https://x.internal/", "https://fixture.example.invalid\\@bad.invalid/",
])
def test_unsafe_url_syntax_rejected(url):
    with pytest.raises(GuardError, match="invalid_url"):
        validate_url(url)


def test_allowed_url_uses_correct_host_port_and_path():
    assert validate_url("https://Example.invalid:443/a?x=1#ignored") == (
        "https", "example.invalid", 443, "/a?x=1"
    )


def test_real_connection_address_is_pinned_to_validated_dns():
    seen = []

    def request(scheme, host, port, target, address, deadline, clock):
        seen.append((scheme, host, port, target, address))
        return ok_response()

    outcome = guarded_fetch(SITE, resolve=resolve_public, request=request)
    assert outcome == FetchResult(200, b"safe", 0, 1)
    assert seen == [("https", "fixture.example.invalid", 443, "/ok",
                     (socket.AF_INET, "1.1.1.1"))]


def test_dns_rebinding_second_hop_private_is_rejected_before_connect():
    received = []
    responses = iter([HopResponse(302, {"location": "/next"}, b"")])

    def resolver(host, port):
        return PUBLIC if not received else [(socket.AF_INET, "169.254.169.254")]

    def request(*args):
        received.append(args[4])
        return next(responses)

    with pytest.raises(GuardError, match="dns_non_global"):
        guarded_fetch(SITE, resolve=resolver, request=request)
    assert received == [(socket.AF_INET, "1.1.1.1")]


def test_redirect_to_private_host_rejected_without_second_connection():
    received = []

    def request(*args):
        received.append(args[4])
        return HopResponse(302, {"location": "http://private.example.invalid/"}, b"")

    def resolver(host, port):
        return [(socket.AF_INET, "10.4.0.8")] if host.startswith("private.") else PUBLIC

    with pytest.raises(GuardError, match="dns_non_global"):
        guarded_fetch(SITE, resolve=resolver, request=request)
    assert len(received) == 1


def test_redirect_with_private_ip_literal_rejected_before_dns():
    received = []

    def request(*args):
        received.append(args[4])
        return HopResponse(302, {"location": "http://169.254.169.254/"}, b"")

    with pytest.raises(GuardError, match="invalid_url"):
        guarded_fetch(SITE, resolve=resolve_public, request=request)
    assert len(received) == 1


def test_redirect_with_unsupported_scheme_rejected():
    with pytest.raises(GuardError, match="invalid_url"):
        guarded_fetch(
            SITE, resolve=resolve_public,
            request=lambda *args: HopResponse(302, {"location": "file:///etc/passwd"}, b""),
        )


def test_relative_redirect_to_second_public_hop_passes():
    locations = []

    def request(scheme, host, port, target, address, deadline, clock):
        locations.append(target)
        return (HopResponse(302, {"location": "/end"}, b"")
                if target == "/ok" else HopResponse(200, {}, b"end"))

    result = guarded_fetch(SITE, resolve=resolve_public, request=request)
    assert result == FetchResult(200, b"end", 1, 2)
    assert locations == ["/ok", "/end"]


def test_redirect_limit_is_five_and_denies_sixth():
    calls = []

    def request(*args):
        calls.append(args[3])
        return HopResponse(302, {"location": "/next"}, b"")

    with pytest.raises(GuardError, match="redirect_limit"):
        guarded_fetch(SITE, resolve=resolve_public, request=request)
    assert len(calls) == 6


def test_redirect_without_location_rejected():
    with pytest.raises(GuardError, match="redirect_missing_location"):
        guarded_fetch(SITE, resolve=resolve_public,
                      request=lambda *args: HopResponse(302, {}, b""))


def test_oversized_body_rejected():
    with pytest.raises(GuardError, match="response_too_large"):
        guarded_fetch(
            SITE, resolve=resolve_public,
            request=lambda *args: HopResponse(200, {}, b"x" * (MAX_BYTES + 1)),
        )


def test_deadline_after_response_is_enforced():
    clock = [0]

    def slow(*args):
        clock[0] = 11
        return HopResponse(200, {}, b"late")

    with pytest.raises(GuardError, match="deadline_exceeded"):
        guarded_fetch(SITE, resolve=resolve_public, request=slow,
                      monotonic=lambda: clock[0])


def test_deadline_error_from_connector_is_propagated():
    def timeout(*args):
        raise GuardError("transport_error_TimeoutError")

    with pytest.raises(GuardError, match="transport_error_TimeoutError"):
        guarded_fetch(SITE, resolve=resolve_public, request=timeout)


def test_two_concurrent_slots_and_recovery_after_release():
    gate = ConcurrencyGate()
    entered = 0
    active = 0
    peak = 0
    lock = threading.Lock()
    both_entered = threading.Event()
    release = threading.Event()

    def delayed(*args):
        nonlocal entered, active, peak
        with lock:
            entered += 1
            active += 1
            peak = max(peak, active)
            if entered == 2:
                both_entered.set()
        assert release.wait(3)
        with lock:
            active -= 1
        return HopResponse(200, {}, b"ok")

    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = [pool.submit(gate.fetch, SITE, resolve=resolve_public,
                               request=delayed) for _ in range(2)]
        assert both_entered.wait(3)
        with pytest.raises(GuardError, match="concurrency_limit"):
            gate.fetch(SITE, resolve=resolve_public, request=ok_response)
        release.set()
        assert all(item.result(timeout=3).final_status == 200 for item in pending)
        assert peak == 2
    assert gate.fetch(SITE, resolve=resolve_public, request=ok_response).final_status == 200
