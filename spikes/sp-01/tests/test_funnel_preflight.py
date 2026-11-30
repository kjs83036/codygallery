"""합성 Funnel 프록시가 실제 DB 환경 및 잘못된 외부 호스트를 거부하는지 확인한다."""

import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from funnel_preflight import probe_servers, validate_public_host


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
