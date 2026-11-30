"""원격 실험기의 실행 전 SSH 대상 검증. 외부 접속을 수행하지 않는다."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_remote_backup import run


@pytest.mark.parametrize("host,user", [
    ("invalid;command", "test"),
    ("example.invalid", "test;command"),
    ("", "test"),
])
def test_remote_target_validation_prevents_any_side_effect(tmp_path, host, user):
    key = tmp_path / "dummy-key"
    key.write_text("synthetic, not a key", encoding="utf-8")
    report_path = tmp_path / "report.json"
    with pytest.raises(ValueError, match="invalid_ssh_target"):
        run(report_path, host, user, key)
    assert not report_path.exists()


def test_missing_key_rejected_before_ssh(tmp_path):
    report_path = tmp_path / "report.json"
    with pytest.raises(ValueError, match="invalid_ssh_target"):
        run(report_path, "example.invalid", "test", tmp_path / "missing")
    assert not report_path.exists()
