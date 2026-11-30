"""IPv4·IPv6 및 합성 DB 격리 실행기의 입력·자원 확인 회귀."""

from pathlib import Path
import socket
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_ipv6_canary as subject


@pytest.mark.parametrize("family,address", [
    (socket.AF_INET, "169.254.169.254"),
    (socket.AF_INET, "127.0.0.1"),
    (socket.AF_INET, "10.10.10.10"),
    (socket.AF_INET6, "fd12:abcd::1"),
    (socket.AF_INET6, "fe80::1"),
    (socket.AF_INET6, "::ffff:169.254.169.254"),
    (socket.AF_INET6, "ff02::1"),
])
def test_private_linklocal_and_metadata_lookalikes_are_denied(family, address):
    assert subject.check_address_guard(family, address)


def test_public_answers_not_mistaken_for_blocked_addresses():
    assert not subject.check_address_guard(socket.AF_INET, "1.1.1.1")
    assert not subject.check_address_guard(socket.AF_INET6, "2606:4700:4700::1111")


def test_conflicting_probe_modes_fail_before_docker():
    with pytest.raises(ValueError, match="probe_mode_conflict"):
        subject.probe("owned-only", "10.0.0.1", "ipv4", get=True, fake_db=True)


def test_probe_sets_nonroot_and_network_isolation(monkeypatch):
    captured = []

    def run(*args, timeout=30):
        captured.extend(args)
        return subprocess.CompletedProcess(args, 0, '{"connected":false,"body_matches":false}')

    monkeypatch.setattr(subject, "docker", run)
    result = subject.probe(
        "cg-owned-network", "10.10.20.30", "ipv4", get=False, fake_db=True,
    )
    assert result["connected"] is False
    args = tuple(captured)
    assert args[args.index("--network") + 1] == "cg-owned-network"
    assert args[args.index("--user") + 1] == "10001:10001"
    assert args[args.index("--cap-drop") + 1] == "ALL"
    assert "--read-only" in args
    assert "no-new-privileges" in args
    assert "5432" in args


def test_resource_absence_requires_a_known_error(monkeypatch):
    def nonexistent(*_args, timeout=30):
        return subprocess.CompletedProcess([], 1, "", "Error: No such container: cg-owned")

    monkeypatch.setattr(subject, "docker", nonexistent)
    assert subject.resource_exists("container", "cg-owned") is False

    def unauthorized(*_args, timeout=30):
        return subprocess.CompletedProcess([], 1, "", "permission denied")

    monkeypatch.setattr(subject, "docker", unauthorized)
    assert subject.resource_exists("container", "cg-owned") is None
