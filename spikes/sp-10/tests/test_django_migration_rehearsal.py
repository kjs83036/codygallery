"""SP-10 격리 Django migration 검증의 출력 파일 보존과 범위를 검사."""

from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_django_migration_rehearsal import run, wait_for_host_postgres


def test_django_migration_rehearsal_never_overwrites_existing_evidence(tmp_path):
    output = tmp_path / "result.json"
    output.write_text("기존 증거\n", encoding="utf-8")
    with pytest.raises(ValueError, match="output_exists"):
        run(output)
    assert output.read_text(encoding="utf-8") == "기존 증거\n"


def test_host_postgres_auth_waits_through_initial_connection_race(monkeypatch):
    import psycopg

    attempts = []
    sleeps = []

    class Connected:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def connect(**kwargs):
        attempts.append(kwargs)
        if len(attempts) < 3:
            raise psycopg.OperationalError("합성 포트 초기화 중")
        return Connected()

    monkeypatch.setattr(psycopg, "connect", connect)
    monkeypatch.setattr("run_django_migration_rehearsal.time.sleep", sleeps.append)
    assert wait_for_host_postgres(port=15432, password="synthetic", attempts=4) == 3
    assert len(attempts) == 3
    assert sleeps == [0.25, 0.25]
    assert attempts[0]["host"] == "127.0.0.1"
    assert attempts[0]["password"] == "synthetic"


def test_host_postgres_auth_fails_closed_at_retry_limit(monkeypatch):
    import psycopg

    def never_ready(**_kwargs):
        raise psycopg.OperationalError("합성 접속 실패")

    monkeypatch.setattr(psycopg, "connect", never_ready)
    monkeypatch.setattr("run_django_migration_rehearsal.time.sleep", lambda _seconds: None)
    with pytest.raises(RuntimeError, match="postgres_host_auth_not_ready"):
        wait_for_host_postgres(port=15432, password="synthetic", attempts=3)
