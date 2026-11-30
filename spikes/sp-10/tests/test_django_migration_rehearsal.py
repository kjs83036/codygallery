"""SP-10 격리 Django migration 검증의 출력 파일 보존과 범위를 검사."""

from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_django_migration_rehearsal import run


def test_django_migration_rehearsal_never_overwrites_existing_evidence(tmp_path):
    output = tmp_path / "result.json"
    output.write_text("기존 증거\n", encoding="utf-8")
    with pytest.raises(ValueError, match="output_exists"):
        run(output)
    assert output.read_text(encoding="utf-8") == "기존 증거\n"
