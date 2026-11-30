"""SP-07 공개 안전 redirect 테스트용 정적 산출물 재현."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_redirect_fixture import BIG_BYTES, SOURCE, prepare


def test_fixture_generation_is_exact_and_oversize(tmp_path):
    output = tmp_path / "redirect-run"
    prepare(output)
    assert (output / "_redirects").read_bytes() == (SOURCE / "_redirects").read_bytes()
    assert (output / "safe-ok.json").read_bytes() == (SOURCE / "safe-ok.json").read_bytes()
    assert (output / "large.txt").stat().st_size == BIG_BYTES == 1_048_577
    assert (output / "large.txt").read_bytes() == b"X" * BIG_BYTES


def test_existing_fixture_output_is_never_overwritten(tmp_path):
    output = tmp_path / "redirect-run"
    output.mkdir()
    (output / "existing.txt").write_text("preserve", encoding="utf-8")
    with pytest.raises(ValueError, match="output_already_exists"):
        prepare(output)
    assert (output / "existing.txt").read_text(encoding="utf-8") == "preserve"
