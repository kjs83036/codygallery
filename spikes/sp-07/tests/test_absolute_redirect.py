"""소유 Cloudflare 절대 Location 검사 계약의 독립 회귀."""

from pathlib import Path
import socket
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_absolute_redirect import DESTINATION, DEST_HOST, PREVIEW, PREVIEW_HOST
from guarded_http import FetchResult, GuardError, HopResponse, guarded_fetch


@pytest.fixture
def redirects_fixture() -> str:
    return (Path(__file__).resolve().parents[1] /
            "fixtures" / "absolute-001" / "_redirects").read_text(
                encoding="utf-8",
            ).strip()


def test_owned_preview_fixture_is_absolute_and_scoped(redirects_fixture):
    assert redirects_fixture == f"/absolute-target {DESTINATION} 302"
    assert DEST_HOST != PREVIEW_HOST
    assert PREVIEW.startswith("https://" + PREVIEW_HOST + "/")


def test_absolute_redirect_to_public_site_preserves_host_and_sni():
    connections = []

    def request(scheme, host, port, target, address, deadline, clock):
        connections.append((scheme, host, port, target, address))
        if host == PREVIEW_HOST:
            return HopResponse(302, {"location": DESTINATION}, b"")
        return HopResponse(200, {}, b"owned-public")

    result = guarded_fetch(
        PREVIEW,
        resolve=lambda _host, _port: [(socket.AF_INET, "1.1.1.1")],
        request=request,
    )
    assert result == FetchResult(200, b"owned-public", 1, 2)
    assert [item[1] for item in connections] == [PREVIEW_HOST, DEST_HOST]


@pytest.mark.parametrize("address,family", [
    ("10.13.37.2", socket.AF_INET),
    ("172.31.0.2", socket.AF_INET),
    ("169.254.169.254", socket.AF_INET),
    ("fd00::2", socket.AF_INET6),
    ("::ffff:10.13.37.2", socket.AF_INET6),
])
def test_absolute_redirect_with_private_dns_aborts_before_next_socket(
    address, family,
):
    connections = []
    lookups = []

    def resolver(host, port):
        lookups.append(host)
        return ([(socket.AF_INET, "1.1.1.1")] if host == PREVIEW_HOST
                else [(family, address)])

    def request(scheme, host, port, target, ip, deadline, clock):
        connections.append(host)
        return HopResponse(302, {"location": DESTINATION}, b"")

    with pytest.raises(GuardError, match="dns_non_global"):
        guarded_fetch(PREVIEW, resolve=resolver, request=request)
    assert lookups == [PREVIEW_HOST, DEST_HOST]
    assert connections == [PREVIEW_HOST]


def test_absolute_redirect_to_private_literal_rejected_before_resolution():
    dns_hosts = []
    request_hosts = []

    def resolver(host, port):
        dns_hosts.append(host)
        return [(socket.AF_INET, "1.1.1.1")]

    def request(scheme, host, port, target, ip, deadline, clock):
        request_hosts.append(host)
        return HopResponse(302, {"location": "http://10.13.37.2/"}, b"")

    with pytest.raises(GuardError, match="invalid_url"):
        guarded_fetch(PREVIEW, resolve=resolver, request=request)
    assert dns_hosts == [PREVIEW_HOST]
    assert request_hosts == [PREVIEW_HOST]
