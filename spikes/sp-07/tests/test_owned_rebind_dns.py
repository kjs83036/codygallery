"""제어 DNS 패킷과 두 번째 hop 공인→사설 전환의 회귀."""

from pathlib import Path
import socket
import struct
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guarded_http import GuardError, HopResponse, guarded_fetch
from owned_rebind_dns import OWNED_HOST, OwnedDnsError, OwnedDnsServer, encode_question, resolve_owned


@pytest.fixture
def owned_server():
    server = OwnedDnsServer(("127.0.0.1", 0), "1.1.1.1", "10.2.4.8")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_dns_question_is_confined_to_owned_host():
    assert encode_question(OWNED_HOST).endswith(b"\x00\x00\x01\x00\x01")
    with pytest.raises(OwnedDnsError, match="foreign_dns_question"):
        encode_question("attacker.example")


def test_real_udp_response_public_then_owned_private(owned_server, monkeypatch):
    import owned_rebind_dns
    monkeypatch.setattr(owned_rebind_dns, "DNS_PORT", owned_server.server_address[1])
    resolver = lambda: resolve_owned(OWNED_HOST, 443, "127.0.0.1")
    assert resolver() == [(socket.AF_INET, "1.1.1.1")]
    assert resolver() == [(socket.AF_INET, "10.2.4.8")]


def test_guarded_fetch_rebinds_after_actual_302_and_never_calls_private(owned_server, monkeypatch):
    import owned_rebind_dns
    monkeypatch.setattr(owned_rebind_dns, "DNS_PORT", owned_server.server_address[1])
    addresses = []

    def request(_scheme, _host, _port, _target, address, _deadline, _clock):
        addresses.append(address)
        return HopResponse(302, {"location": "/safe-ok.json"}, b"")

    with pytest.raises(GuardError, match="dns_non_global"):
        guarded_fetch(
            f"https://{OWNED_HOST}/safe302",
            resolve=lambda host, port: resolve_owned(host, port, "127.0.0.1"),
            request=request,
        )
    assert addresses == [(socket.AF_INET, "1.1.1.1")]


def test_modified_dns_packet_is_rejected(owned_server, monkeypatch):
    import owned_rebind_dns
    monkeypatch.setattr(owned_rebind_dns, "DNS_PORT", owned_server.server_address[1])
    with pytest.raises(GuardError, match="controlled_dns_error"):
        resolve_owned("unowned.example.invalid", 80, "127.0.0.1")


def test_server_rejects_non_dns_or_foreign_questions(owned_server):
    with pytest.raises(OwnedDnsError, match="short_dns_packet"):
        owned_server.respond(b"\x00" * 5)
    invalid = struct.pack("!6H", 1, 0x0100, 1, 0, 0, 0) + b"\x07foreign\x07example\x00\x00\x01\x00\x01"
    with pytest.raises(OwnedDnsError, match="unsupported_dns_question"):
        owned_server.respond(invalid)
