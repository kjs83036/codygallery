"""일회용 PG17에서 Django ORM migration 적용·롤백·트랜잭션 실패를 실증한다."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import secrets
import socket
import subprocess
import time
from uuid import uuid4

from release_gate import ReleaseBlocked, make_artifact, make_candidate, validate_candidate
from run_schema_migration import cmd, exists_container


IMAGE = "postgres:17-alpine"
DB_USER = "cg_sp10_django"
DB_NAME = "cg_sp10_django"
APP = "sp10_gallery_fixture"
TABLE = "sp10_fixture_work"


def add_check(report: dict, name: str, condition: bool) -> None:
    report["checks"].append({"case": name, "pass": bool(condition)})


def columns(connection) -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s "
            "ORDER BY ordinal_position",
            [TABLE],
        )
        return [row[0] for row in cursor.fetchall()]


def rows_digest(connection) -> tuple[int, str]:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT id, url_key, title FROM {TABLE} ORDER BY id")
        rows = cursor.fetchall()
    digest = sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()
    return len(rows), digest


def migrated(connection, name: str) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM django_migrations WHERE app=%s AND name=%s",
            [APP, name],
        )
        return cursor.fetchone()[0] == 1


def wait_for_host_postgres(*, port: int, password: str, attempts: int = 60) -> int:
    """컨테이너 내부 준비와 별도로 호스트 포트의 실제 인증 연결을 확인한다."""
    from psycopg import OperationalError, connect

    for attempt in range(1, attempts + 1):
        try:
            with connect(
                host="127.0.0.1", port=port, dbname=DB_NAME,
                user=DB_USER, password=password, sslmode="disable", connect_timeout=2,
            ):
                return attempt
        except OperationalError:
            if attempt < attempts:
                time.sleep(0.25)
    raise RuntimeError("postgres_host_auth_not_ready")


def migration_checks(report: dict, *, port: int, password: str) -> None:
    from django.conf import settings

    if settings.configured:
        raise RuntimeError("django_settings_already_configured")
    settings.configure(
        SECRET_KEY="sp10-isolated-schema-fixture",
        INSTALLED_APPS=[APP],
        DATABASES={
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": DB_NAME,
                "USER": DB_USER,
                "PASSWORD": password,
                "HOST": "127.0.0.1",
                "PORT": str(port),
                "CONN_MAX_AGE": 0,
                "OPTIONS": {"sslmode": "disable", "connect_timeout": 3},
            },
        },
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        USE_TZ=True,
    )
    import django
    django.setup()

    from django.core.management import call_command
    from django.db import connection, transaction
    from django.db.migrations.executor import MigrationExecutor

    def migrate(name: str) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([(APP, name)])

    try:
        migrate("0001_initial")
        add_check(report, "django_initial_migration_recorded", migrated(connection, "0001_initial"))
        add_check(report, "django_initial_columns", columns(connection) == ["id", "url_key", "title"])
        with connection.cursor() as cursor:
            cursor.executemany(
                f"INSERT INTO {TABLE}(url_key,title) VALUES (%s,%s)",
                [
                    ("https://example.invalid/a", "합성 A"),
                    ("https://example.invalid/b", "합성 B"),
                    ("https://example.invalid/c", "합성 C"),
                ],
            )
        initial_count, initial_digest = rows_digest(connection)
        report["initial_rows_sha256"] = initial_digest
        add_check(report, "django_initial_three_rows", initial_count == 3)

        migrate("0002_status")
        add_check(report, "django_forward_migration_recorded", migrated(connection, "0002_status"))
        add_check(
            report, "django_forward_status_column",
            columns(connection) == ["id", "url_key", "title", "status"],
        )
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT status FROM {TABLE} ORDER BY id")
            statuses = [row[0] for row in cursor.fetchall()]
        add_check(report, "django_forward_default_visible", statuses == ["visible"] * 3)
        add_check(report, "django_forward_preserves_rows", rows_digest(connection) == (3, initial_digest))

        try:
            call_command("makemigrations", APP, check=True, dry_run=True, verbosity=0)
        except SystemExit as exc:
            raise RuntimeError("django_model_migration_mismatch") from exc
        add_check(report, "django_models_match_migrations", True)

        migrate("0001_initial")
        add_check(report, "django_backward_migration_recorded", not migrated(connection, "0002_status"))
        add_check(report, "django_backward_drops_status", columns(connection) == ["id", "url_key", "title"])
        add_check(report, "django_backward_preserves_rows", rows_digest(connection) == (3, initial_digest))

        migrate("0002_status")
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(f"ALTER TABLE {TABLE} ADD COLUMN partial_migration_probe text")
                    cursor.execute(f"UPDATE {TABLE} SET title = '임시 변경'")
                raise RuntimeError("injected_migration_failure")
        except RuntimeError as exc:
            if str(exc) != "injected_migration_failure":
                raise
        add_check(report, "failed_migration_has_no_partial_column",
                  "partial_migration_probe" not in columns(connection))
        add_check(report, "failed_migration_keeps_django_history", migrated(connection, "0002_status"))
        add_check(report, "failed_migration_preserves_rows", rows_digest(connection) == (3, initial_digest))

        files = make_artifact([{"name": "합성 작품", "url": "https://example.invalid/a"}])
        sha = "a" * 40
        manifest = make_candidate(
            files, commit=sha, safety_sequence=1, schema_min=2, schema_max=2,
        )
        receipt = {
            "run_id": "django-migration-fixture", "head_sha": sha,
            "artifact_sha256": manifest["artifact_sha256"],
            "conclusion": "success",
            "checks": {"unit": "success", "security": "success", "safety": "success"},
        }
        blocked = False
        try:
            validate_candidate(
                files, manifest, receipt, trusted_commit=sha,
                trusted_safety_sequence=1, blocked_urls=frozenset(),
                schema_version=3, smoke_ok=True,
            )
        except ReleaseBlocked as exc:
            blocked = str(exc) == "schema_incompatible"
        add_check(report, "django_new_schema_blocks_old_release", blocked)
        report["final_django_migration"] = "0002_status"
    finally:
        connection.close()


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_exists")
    container = "cg-sp10-django-" + uuid4().hex[:12]
    password = secrets.token_hex(20)
    created = False
    may_need_cleanup = False
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": "disposable PG17, host 127.0.0.1 bound only, isolated synthetic fixture",
        "checks": [], "status": "IN_PROGRESS", "actual_product_django_migration": False,
    }
    try:
        cmd(["docker", "image", "inspect", IMAGE])
        if exists_container(container):
            raise RuntimeError("container_name_collision")
        may_need_cleanup = True

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        cmd([
            "docker", "run", "-d", "--rm", "--name", container,
            "--network", "bridge", "--restart", "no",
            "--publish", f"127.0.0.1:{port}:5432",
            "--tmpfs", "/var/lib/postgresql/data:rw,nosuid,nodev",
            "-e", f"POSTGRES_USER={DB_USER}", "-e", f"POSTGRES_DB={DB_NAME}",
            "-e", f"POSTGRES_PASSWORD={password}", IMAGE,
        ], timeout=60)
        created = True
        raw_binding = cmd([
            "docker", "inspect", "--format",
            "{{json .HostConfig.PortBindings}}", container,
        ])
        binding = json.loads(raw_binding).get("5432/tcp", [])
        add_check(
            report, "postgres_port_only_on_loopback",
            binding == [{"HostIp": "127.0.0.1", "HostPort": str(port)}],
        )
        if not report["checks"][-1]["pass"]:
            raise RuntimeError("postgres_port_scope_invalid")
        mounts = json.loads(cmd([
            "docker", "inspect", "--format", "{{json .Mounts}}", container,
        ]))
        add_check(report, "postgres_uses_no_persistent_volume",
                  all(item.get("Type") != "volume" for item in mounts))
        if not report["checks"][-1]["pass"]:
            raise RuntimeError("persistent_postgres_volume_unexpected")
        for _ in range(60):
            result = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-U", DB_USER, "-d", DB_NAME],
                capture_output=True, text=True, timeout=10,
            )
            if result.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("postgres_not_ready")
        report["host_connection_attempts"] = wait_for_host_postgres(
            port=port, password=password,
        )
        add_check(report, "postgres_host_auth_ready", True)
        migration_checks(report, port=port, password=password)
        report["status"] = "PASS" if all(item["pass"] for item in report["checks"]) else "FAIL"
    except Exception as exc:
        report["status"] = "FAIL"
        report["failure_type"] = type(exc).__name__
        report["failure_code"] = (
            str(exc).splitlines()[0][:80]
            if str(exc) == "django_model_migration_mismatch"
            else type(exc).__name__
        )
    finally:
        cleanup_ok = True
        if may_need_cleanup and (created or exists_container(container)):
            subprocess.run(
                ["docker", "rm", "-f", "-v", container],
                capture_output=True, text=True, timeout=30,
            )
            cleanup_ok = not exists_container(container)
        report["cleanup_confirmed"] = cleanup_ok
        if not cleanup_ok:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_type": result.get("failure_type"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
