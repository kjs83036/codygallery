"""SP-02a: 일회용 PostgreSQL에서 동시 URL 등록·버전 경쟁·outbox 원자성 검사."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import time
from uuid import uuid4


DB_IMAGE = "postgres:17-alpine"


def cmd(args: list[str], *, stdin: str | None = None, timeout: int = 40,
        expected_success: bool = True) -> str:
    result = subprocess.run(args, input=stdin, text=True, capture_output=True,
                            encoding="utf-8", errors="replace", timeout=timeout)
    if expected_success and result.returncode != 0:
        raise RuntimeError("process_" + args[1] + "_failed")
    if not expected_success and result.returncode == 0:
        raise RuntimeError("expected_transaction_error_not_raised")
    return result.stdout.strip()


def psql(name: str, password: str, sql: str, *, expect_error: bool = False) -> str:
    args = ["docker", "exec", "-i", "-e", f"PGPASSWORD={password}",
            name, "psql", "-U", "cg_spike", "-d", "cg_spike", "-X", "-q",
            "-t", "-A", "-v", "ON_ERROR_STOP=1", "-f", "-"]
    return cmd(args, stdin=sql, expected_success=not expect_error)


def scalar(name: str, password: str, sql: str) -> int:
    return int(psql(name, password, sql))


def docker_resource_state(kind: str, name: str) -> bool | None:
    """True=존재, False=확인된 부재, None=데몬·권한·시간 초과 등 확인 실패."""
    try:
        result = subprocess.run(["docker", kind, "inspect", name], capture_output=True,
                                text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    detail = (result.stderr + result.stdout).lower()
    if (name.lower() in detail and
            ("no such" in detail or (kind == "network" and "not found" in detail))):
        return False
    return None


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output already exists")
    suffix = uuid4().hex[:12]
    network = "cg-sp02-net-" + suffix
    container = "cg-sp02-db-" + suffix
    volume = "cg-sp02-data-" + suffix
    password = secrets.token_hex(20)
    created_network = False
    created_volume = False
    created_container = False
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(),
              "environment": "synthetic PG17 / isolated Docker --internal / no published ports",
              "checks": [], "status": "IN_PROGRESS"}
    try:
        cmd(["docker", "image", "inspect", DB_IMAGE])
        # 이름 충돌이나 부분 실패 시 타 작업의 리소스를 삭제하지 않는다.
        for kind, name in (("network", network), ("volume", volume), ("container", container)):
            state = docker_resource_state(kind, name)
            if state is not False:
                raise RuntimeError("preexisting_or_unknown_docker_resource")
        created_network = True  # create 명령이 실패하더라도 생성된 리소스는 정리 대상
        cmd(["docker", "network", "create", "--internal", network])
        created_volume = True
        cmd(["docker", "volume", "create", "--label", "codygallery.spike=sp02", volume])
        created_container = True
        cmd(["docker", "run", "-d", "--name", container, "--network", network,
             "--restart", "no", "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
             "-e", "POSTGRES_USER=cg_spike", "-e", "POSTGRES_DB=cg_spike",
             "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE])

        for _ in range(60):
            ready = subprocess.run(["docker", "exec", container, "pg_isready", "-U", "cg_spike",
                                    "-d", "cg_spike"], capture_output=True, timeout=10)
            if ready.returncode == 0:
                break
            time.sleep(0.3)
        else:
            raise RuntimeError("postgres_not_ready")

        psql(container, password, """
            CREATE TABLE works (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                url_key text NOT NULL UNIQUE,
                title text NOT NULL,
                version integer NOT NULL DEFAULT 1
            );
            CREATE TABLE outbox (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                work_id bigint NOT NULL REFERENCES works(id),
                version integer NOT NULL,
                kind text NOT NULL,
                UNIQUE(work_id,version)
            );
        """)

        create_sql = """
            BEGIN;
            WITH inserted AS (
                INSERT INTO works (url_key,title) VALUES ('https://example.invalid/site','first')
                ON CONFLICT (url_key) DO NOTHING RETURNING id,version
            )
            INSERT INTO outbox(work_id,version,kind)
                SELECT id,version,'created' FROM inserted;
            COMMIT;
        """
        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=20) as pool:
            list(pool.map(lambda _: psql(container, password, create_sql), range(20)))
        report["concurrent_create_seconds"] = round(time.monotonic() - start, 3)
        one_work = scalar(container, password, "SELECT count(*) FROM works;") == 1
        one_event = scalar(container, password, "SELECT count(*) FROM outbox;") == 1
        report["checks"].append({"case": "20_concurrent_same_key_one_row", "pass": one_work})
        report["checks"].append({"case": "20_concurrent_one_outbox_event", "pass": one_event})

        # 같은 요청을 다시 보내도 중복 작업이 쌓이지 않아야 한다.
        psql(container, password, create_sql)
        repeat_ok = scalar(container, password, "SELECT count(*) FROM outbox;") == 1
        report["checks"].append({"case": "replay_no_duplicate_event", "pass": repeat_ok})

        rollback_sql = """
            BEGIN;
            WITH inserted AS (
                INSERT INTO works(url_key,title) VALUES ('https://example.invalid/rollback','temp')
                RETURNING id,version
            )
            INSERT INTO outbox(work_id,version,kind)
                SELECT id,version,'created' FROM inserted;
            ROLLBACK;
        """
        psql(container, password, rollback_sql)
        no_rolled_back_work = scalar(container, password,
            "SELECT count(*) FROM works WHERE url_key='https://example.invalid/rollback';") == 0
        no_rolled_back_event = scalar(container, password,
            "SELECT count(*) FROM outbox;") == 1
        report["checks"].append({"case": "rollback_removes_uncommitted_work", "pass": no_rolled_back_work})
        report["checks"].append({"case": "rollback_removes_uncommitted_outbox", "pass": no_rolled_back_event})

        # 트랜잭션 내부 오류 뒤 연결을 종료해도 일관된 원자성을 유지하는지 검사.
        failure_sql = """
            BEGIN;
            WITH inserted AS (
                INSERT INTO works(url_key,title) VALUES ('https://example.invalid/error','temp')
                RETURNING id,version
            )
            INSERT INTO outbox(work_id,version,kind)
                SELECT id,version,'created' FROM inserted;
            SELECT 1/0;
            COMMIT;
        """
        psql(container, password, failure_sql, expect_error=True)
        error_rolled_back = scalar(container, password,
            "SELECT count(*) FROM works WHERE url_key='https://example.invalid/error';") == 0
        report["checks"].append({"case": "error_in_transaction_rolls_back", "pass": error_rolled_back})

        update_sql = """
            BEGIN;
            WITH changed AS (
                UPDATE works SET title='second',version=version+1
                WHERE url_key='https://example.invalid/site' AND version=1
                RETURNING id,version
            )
            INSERT INTO outbox(work_id,version,kind)
                SELECT id,version,'updated' FROM changed;
            COMMIT;
        """
        with ThreadPoolExecutor(max_workers=20) as pool:
            list(pool.map(lambda _: psql(container, password, update_sql), range(20)))
        one_version = scalar(container, password,
            "SELECT count(*) FROM works WHERE title='second' AND version=2;") == 1
        one_update_event = scalar(container, password,
            "SELECT count(*) FROM outbox WHERE version=2 AND kind='updated';") == 1
        report["checks"].append({"case": "20_concurrent_version_update_one_winner", "pass": one_version})
        report["checks"].append({"case": "20_concurrent_update_one_event", "pass": one_update_event})
        report["status"] = "PASS" if all(c["pass"] for c in report["checks"]) else "FAIL"
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = str(exc).splitlines()[0][:100]
    finally:
        cleanup = []
        if created_container:
            if docker_resource_state("container", container) is True:
                subprocess.run(["docker", "rm", "-f", "-v", container], capture_output=True)
            cleanup.append(docker_resource_state("container", container) is False)
        if created_volume:
            if docker_resource_state("volume", volume) is True:
                subprocess.run(["docker", "volume", "rm", volume], capture_output=True)
            cleanup.append(docker_resource_state("volume", volume) is False)
        if created_network:
            if docker_resource_state("network", network) is True:
                subprocess.run(["docker", "network", "rm", network], capture_output=True)
            cleanup.append(docker_resource_state("network", network) is False)
        report["cleanup_confirmed"] = all(cleanup)
        if not report["cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({"status": result["status"],
                      "checks_passed": sum(bool(c["pass"]) for c in result["checks"]),
                      "checks_total": len(result["checks"]),
                      "cleanup_confirmed": result["cleanup_confirmed"],
                      "failure_code": result.get("failure_code")}, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
