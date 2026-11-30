from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_schema_migration import run


def test_schema_rehearsal_never_overwrites_existing_evidence(tmp_path):
    output = tmp_path / "result.json"
    output.write_text("existing\n", encoding="utf-8")
    with pytest.raises(ValueError, match="output_exists"):
        run(output)
