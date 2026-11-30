"""합성 Funnel 프록시가 실제 DB 환경 및 잘못된 외부 호스트를 거부하는지 확인한다."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from funnel_preflight import probe_servers, validate_public_host
from run_funnel_https import run


def test_non_synthetic_database_url_never_starts(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://should-not-connect.invalid/db")
    with pytest.raises(ValueError, match="non-synthetic"):
        with probe_servers("t" * 40):
            pytest.fail("실제 DB 환경에서 실험 서버가 실행됨")


def test_external_host_must_be_exact_tailscale_node():
    assert validate_public_host("test.example-tailnet.ts.net") == "test.example-tailnet.ts.net"
    for invalid in ("*.ts.net", "http://test.example-tailnet.ts.net",
                    "test.example-tailnet.ts.net.evil.test", "example.ts.net"):
        with pytest.raises(ValueError):
            validate_public_host(invalid)


def test_existing_funnel_configuration_blocks_before_publication(tmp_path):
    """이미 공개된 경로가 있을 때 기존 구성을 덮어쓰지 않는다."""
    states = [
        {"BackendState": "Running", "Self": {
            "Online": True, "DNSName": "probe.example-tailnet.ts.net."}},
        {"Web": {"443": {"existing": True}}},
    ]
    with patch("run_funnel_https.cli_json", side_effect=states), patch(
        "run_funnel_https.subprocess.Popen"
    ) as start:
        with pytest.raises(RuntimeError, match="preexisting_serve_or_funnel_configuration"):
            run(tmp_path / "blocked.json")
        start.assert_not_called()
    assert not (tmp_path / "blocked.json").exists()
