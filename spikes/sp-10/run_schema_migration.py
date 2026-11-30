"""SP-10 일회용 PostgreSQL 17 schema migration/rollback 실증."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import secrets
import subprocess
import time
from uuid import uuid4

from release_gate import ReleaseBlocked, make_artifact, make_candidate, validate_candidate


DB_IMAGE = "postgres:17-alpine"
DB_USER = "cg_sp10"
DB_NAME = "cg_sp10"


def cmd(args: list[str], *, stdin: str | None = None, timeout: int = 40,
        expected_success: bool = True) -> str:
    result = subprocess.run(
        args, input=stdin, text=True, capture_output=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )
    if expected_success and result.returncode != 0:
        detail = (result.stderr or result.stdout).splitlines()
        suffix = detail[0][:120] if detail else "no_output"
        raise RuntimeError("process_failed:" + args[0] + ":" + suffix)
    if not expected_success and result.returncode == 0:
        raise RuntimeError("expected_process_failure_missing")
    return result.stdout.strip()


def psql(container: str, password: str, sql: str, *, expect_error: bool = False) -> str:
    return cmd(
        ["docker", "exec", "-i", "-e", f"PGPASSWORD={password}", container,
         "psql", "-U", DB_USER, "-d", DB_NAME, "-X", "-q", "-t", "-A",
         "-v", "ON_ERROR_STOP=1", "-f", "-"],
        stdin=sql, expected_success=not expect_error,
    )


def scalar(container: str, password: str, sql: str) -> str:
    return psql(container, password, sql).strip()


def row_digest(container: str, password: str) -> str:
    rows = psql(container, password, """
        SELECT id || E'\\t' || url_key || E'\\t' || title
        FROM works ORDER BY id;
    """)
    return sha256(rows.encode("utf-8")).hexdigest()


def columns(container: str, password: str) -> list[str]:
    raw = scalar(container, password, """
        SELECT string_agg(column_name, ',' ORDER BY ordinal_position)
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name='works';
    """)
    return raw.split(",") if raw else []


def exists_container(name: str) -> bool:
    result = subprocess.run(["docker", "container", "inspect", name],
                            capture_output=True, text=True, timeout=10)
    return result.returncode == 0


def add_check(report: dict, case: str, passed: bool, detail: object = None) -> None:
    item = {"case": case, "pass": bool(passed)}
    if detail is not None:
        item["detail"] = detail
    report["checks"].append(item)


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_exists")
    suffix = uuid4().hex[:12]
    container = "cg-sp10-schema-" + suffix
    password = secrets.token_hex(20)
    created = False
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": "disposable postgres:17-alpine / network none / no published ports",
        "checks": [], "status": "IN_PROGRESS",
    }
    try:
        cmd(["docker", "image", "inspect", DB_IMAGE])
        if exists_container(container):
            raise RuntimeError("container_name_collision")
        created = True
        cmd([
            "docker", "run", "-d", "--name", container, "--network", "none",
            "--restart", "no", "-e", f"POSTGRES_USER={DB_USER}",
            "-e", f"POSTGRES_DB={DB_NAME}", "-e", f"POSTGRES_PASSWORD={password}",
            DB_IMAGE,
        ])
        for _ in range(60):
            ready = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-U", DB_USER, "-d", DB_NAME],
                capture_output=True, timeout=10,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("postgres_not_ready")

        psql(container, password, """
            CREATE TABLE schema_meta(version integer NOT NULL CHECK (version > 0));
            INSERT INTO schema_meta(version) VALUES (2);
            CREATE TABLE works(
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                url_key text NOT NULL UNIQUE,
                title text NOT NULL
            );
            INSERT INTO works(url_key,title) VALUES
                ('https://example.invalid/a','A'),
                ('https://example.invalid/b','B'),
                ('https://example.invalid/c','C');
        """)
        digest_v2 = row_digest(container, password)
        add_check(report, "initial_schema_v2", scalar(container, password,
                  "SELECT version FROM schema_meta;") == "2")
        add_check(report, "initial_columns_v2", columns(container, password) ==
                  ["id", "url_key", "title"], columns(container, password))

        psql(container, password, """
            BEGIN;
            ALTER TABLE works ADD COLUMN status text NOT NULL DEFAULT 'visible'
                CHECK (status IN ('visible','hidden'));
            UPDATE schema_meta SET version=3;
            COMMIT;
        """)
        add_check(report, "migration_v2_to_v3", scalar(container, password,
                  "SELECT version FROM schema_meta;") == "3")
        add_check(report, "migration_adds_status", columns(container, password) ==
                  ["id", "url_key", "title", "status"], columns(container, password))
        add_check(report, "migration_preserves_rows", row_digest(container, password) == digest_v2)
        add_check(report, "migration_default_applied", scalar(container, password,
                  "SELECT count(*) FROM works WHERE status='visible';") == "3")

        psql(container, password, """
            BEGIN;
            ALTER TABLE works DROP COLUMN status;
            UPDATE schema_meta SET version=2;
            COMMIT;
        """)
        add_check(report, "rollback_v3_to_v2", scalar(container, password,
                  "SELECT version FROM schema_meta;") == "2")
        add_check(report, "rollback_restores_columns", columns(container, password) ==
                  ["id", "url_key", "title"], columns(container, password))
        add_check(report, "rollback_preserves_rows", row_digest(container, password) == digest_v2)

        # 다시 v3으로 올린 뒤 실패 migration이 schema/data를 부분 변경하지 않는지 검증한다.
        psql(container, password, """
            BEGIN;
            ALTER TABLE works ADD COLUMN status text NOT NULL DEFAULT 'visible'
                CHECK (status IN ('visible','hidden'));
            UPDATE schema_meta SET version=3;
            COMMIT;
        """)
        psql(container, password, """
            BEGIN;
            ALTER TABLE works ADD COLUMN partial_column text;
            UPDATE schema_meta SET version=4;
            SELECT 1/0;
            COMMIT;
        """, expect_error=True)
        add_check(report, "failed_migration_keeps_v3", scalar(container, password,
                  "SELECT version FROM schema_meta;") == "3")
        add_check(report, "failed_migration_no_partial_column",
                  "partial_column" not in columns(container, password), columns(container, password))
        add_check(report, "failed_migration_preserves_rows", row_digest(container, password) == digest_v2)

        # 실제 DB schema v3에서는 schema 1~2만 지원하는 구버전 앱 rollback을 release gate가 막아야 한다.
        files = make_artifact([{"name": "합성 작품", "url": "https://example.invalid/a"}])
        commit = "a" * 40
        manifest = make_candidate(files, commit=commit, safety_sequence=1,
                                  schema_min=1, schema_max=2)
        receipt = {
            "run_id": "schema-migration-001", "head_sha": commit,
            "artifact_sha256": manifest["artifact_sha256"], "conclusion": "success",
            "checks": {"unit": "success", "security": "success", "safety": "success"},
        }
        blocked = False
        try:
            validate_candidate(
                files, manifest, receipt, trusted_commit=commit,
                trusted_safety_sequence=1, blocked_urls=frozenset(),
                schema_version=3, smoke_ok=True,
            )
        except ReleaseBlocked as exc:
            blocked = str(exc) == "schema_incompatible"
        add_check(report, "old_app_rollback_blocked_on_schema_v3", blocked)

        report["row_digest_sha256"] = digest_v2
        report["final_schema_version"] = int(scalar(container, password,
                                                     "SELECT version FROM schema_meta;"))
        report["status"] = "PASS" if all(c["pass"] for c in report["checks"]) else "FAIL"
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = str(exc).splitlines()[0][:160]
    finally:
        cleanup_confirmed = True
        if created:
            subprocess.run(["docker", "rm", "-f", "-v", container], capture_output=True)
            cleanup_confirmed = not exists_container(container)
        report["cleanup_confirmed"] = cleanup_confirmed
        if not cleanup_confirmed:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    value = run(args.output)
    print(json.dumps({
        "status": value["status"],
        "passed": sum(bool(item["pass"]) for item in value["checks"]),
        "total": len(value["checks"]),
        "cleanup_confirmed": value["cleanup_confirmed"],
        "failure_code": value.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if value["status"] == "PASS" else 2)
