"""SP-01 Django 배포 후보의 운영형 보안 설정 회귀를 검증한다."""

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
MANAGE = ROOT / "spikes" / "sp-01" / "app" / "manage.py"


def _cloud_env(secret: str) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "SP01_ENV": "cloud",
        "DJANGO_SECRET_KEY": secret,
        "ALLOWED_HOSTS": "gallery.example.invalid",
        "DATABASE_URL": "postgresql://sp10:synthetic@127.0.0.1:5432/sp10?sslmode=require",
    })
    return env


def test_cloud_subprocess_ignores_inherited_oauth_fixture(monkeypatch):
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "origin_probe")
    result = subprocess.run(
        [sys.executable, str(MANAGE), "check", "--deploy"],
        cwd=ROOT,
        env=_cloud_env("Sp10SyntheticOnly_4zQ8vN2kL7xR5cT1mP9sW3dF6gH0jK2qV8bN4"),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_django_check_deploy_has_only_deferred_hsts_warnings():
    result = subprocess.run(
        [sys.executable, str(MANAGE), "check", "--deploy"],
        cwd=ROOT,
        env=_cloud_env("Sp10SyntheticOnly_4zQ8vN2kL7xR5cT1mP9sW3dF6gH0jK2qV8bN4"),
        capture_output=True,
        text=True,
        timeout=30,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    warnings = {
        line.split(")", 1)[0].split("(", 1)[1]
        for line in output.splitlines()
        if "(security.W" in line
    }
    assert warnings == {"security.W005", "security.W021"}, output


def test_cloud_secret_rejects_django_insecure_prefix():
    result = subprocess.run(
        [sys.executable, str(MANAGE), "check", "--deploy"],
        cwd=ROOT,
        env=_cloud_env("django-insecure-" + "Ab3_" * 12),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "Explicit cloud secret key required" in result.stderr


def test_cloud_secret_rejects_49_character_boundary():
    result = subprocess.run(
        [sys.executable, str(MANAGE), "check", "--deploy"],
        cwd=ROOT,
        env=_cloud_env("Ab3_" * 12 + "Z"),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "Explicit cloud secret key required" in result.stderr
