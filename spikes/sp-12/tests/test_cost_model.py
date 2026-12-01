"""자동 7일 목표량과 수동 요청량을 분리한 계산 계약."""

from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cost_model import scenarios


def test_daily_capture_counts_at_three_sizes():
    rows = scenarios(1024)
    assert len(rows) == 12
    by_key = {(row["works"], row["manual_per_day_assumption"]): row for row in rows}
    assert by_key[25, 0]["auto_jobs_per_seven_days"] == 25
    assert by_key[100, 5]["avg_daily_capture_jobs"] == round(100 / 7 + 5, 3)
    assert by_key[1000, 20]["avg_daily_png_bytes"] == round(1024 * (1000 / 7 + 20))


def test_invalid_measured_png_size_is_rejected():
    with pytest.raises(ValueError):
        scenarios(0)
