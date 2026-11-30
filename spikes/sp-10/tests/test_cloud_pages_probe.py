from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud_pages_probe import run


def test_probe_rejects_non_sp10_project_before_network_or_file_read(tmp_path):
    with pytest.raises(ValueError, match="invalid_probe_scope"):
        run("codygallery-sp01", [], tmp_path / "missing", tmp_path / "out", 1)


def test_probe_rejects_invalid_deployment_id_before_file_read(tmp_path):
    with pytest.raises(ValueError, match="invalid_deployment_id"):
        run("codygallery-sp10-20261130a", ["not-an-id"],
            tmp_path / "missing", tmp_path / "out", 1)


def test_probe_rejects_repeat_boundary_before_file_read(tmp_path):
    with pytest.raises(ValueError, match="invalid_probe_scope"):
        run("codygallery-sp10-20261130a", [], tmp_path / "missing", tmp_path / "out", 21)
