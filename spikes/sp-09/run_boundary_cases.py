"""SP-09 후속: 합성 PG 스냅샷/이미지 경합·저장소 장애·만료 경계 실증.

실제 운영 계정, 클라우드 자원, 기존 컨테이너·볼륨에 접근하지 않는다.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from boundary_contract import commit_backup, read_backup, retention_cleanup_sql
from run_backup_restore import (
    BACKUP_GENERATION, DB_IMAGE, GET_BLOCKS, GET_OWNERS, GET_ROWS,
    PASSWORD_USER, SYNTHETIC_IMAGES, WORKS_SQL, command, docker_state, postgres,
    psql, read_json, wait_ready,
)
from safety_manifest import (
    RecoveryBlocked, build_public_candidate, create_manifest, reconcile_sql,
    sha256, sign_safety_record, verify_manifest, verify_safety_record,
)


CLOCK = datetime(2026, 11, 30, 12, 30, tzinfo=timezone.utc)
PERIODS = {"click": 7, "error": 14, "report": 90,
           "audit": 365, "daily": 365}
SNAPSHOT_ID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{8}-[0-9A-Fa-f]+\Z")


def storage_blocked(operation, expected: str) -> bool:
    try:
        operation()
    except RecoveryBlocked as exc:
        return str(exc) == expected
    return False


def populate_retention(container: str, password: str) -> dict[str, list[int]]:
    """UTC 경계 이전/정확히 경계/직후, 미처리 신고, 미래 항목을 삽입한다."""
    sql = ["CREATE TABLE retention_records(id INT PRIMARY KEY,category TEXT NOT NULL,"
           "status TEXT NOT NULL,created_at TIMESTAMPTZ NOT NULL);"]
    ids: dict[str, list[int]] = {}
    next_id = 1
    for kind, days in PERIODS.items():
        threshold = CLOCK - timedelta(days=days)
        ids[kind] = []
        for stamp in (threshold - timedelta(microseconds=1), threshold,
                      threshold + timedelta(microseconds=1)):
            ids[kind].append(next_id)
            sql.append(
                "INSERT INTO retention_records VALUES "
                f"({next_id},'{kind}','resolved','{stamp.isoformat()}');"
            )
            next_id += 1
    ids["unresolved"] = [next_id]
    sql.append("INSERT INTO retention_records VALUES "
               f"({next_id},'report','open','2020-01-01T00:00:00+00:00');")
    next_id += 1
    ids["future"] = [next_id]
    sql.append("INSERT INTO retention_records VALUES "
               f"({next_id},'click','resolved','2030-01-01T00:00:00+00:00');")
    psql(container, password, "\n".join(sql), phase="setup_retention_fixture")
    return ids


def retention_ids(container: str, password: str) -> list[int]:
    return read_json(container, password,
                     "SELECT COALESCE(json_agg(id ORDER BY id),'[]'::json) "
                     "FROM retention_records;")


def snapshot_transaction(container: str, password: str) -> tuple[subprocess.Popen, str]:
    """BEGIN/pg_export_snapshot을 유지한 채 다른 세션의 변경을 허용한다."""
    process = subprocess.Popen(
        ["docker", "exec", "-i", "-e", f"PGPASSWORD={password}", container,
         "psql", "-X", "-q", "-t", "-A", "-U", PASSWORD_USER,
         "-d", PASSWORD_USER, "-v", "ON_ERROR_STOP=1", "-f", "-"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, bufsize=1,
    )
    try:
        if process.stdin is None or process.stdout is None:
            raise RuntimeError("snapshot_session_pipe_unavailable")
        process.stdin.write("BEGIN ISOLATION LEVEL REPEATABLE READ;\n")
        process.stdin.write("SELECT pg_export_snapshot();\n")
        process.stdin.flush()
        snapshot = process.stdout.readline().strip()
        if not SNAPSHOT_ID.fullmatch(snapshot):
            raise RuntimeError("snapshot_export_invalid")
        return process, snapshot
    except Exception:
        process.kill()
        process.wait(timeout=10)
        raise


def close_snapshot(process: subprocess.Popen) -> None:
    if process.poll() is None and process.stdin is not None:
        process.stdin.write("COMMIT;\n\\q\n")
        process.stdin.flush()
        process.stdin.close()
    if process.wait(timeout=12) != 0:
        raise RuntimeError("snapshot_export_session_failed")


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    unique = uuid4().hex[:12]
    network = "cg-sp09-bound-net-" + unique
    source = "cg-sp09-bound-source-" + unique
    restore = "cg-sp09-bound-restore-" + unique
    volumes = ["cg-sp09-bound-source-" + unique, "cg-sp09-bound-restore-" + unique]
    resources: list[tuple[str, str]] = []
    password = secrets.token_hex(24)
    signing_key = secrets.token_bytes(32)
    checks: list[dict] = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "isolated PG17, synthetic immutable images, local fault injection, virtual clock",
        "status": "IN_PROGRESS", "checks": checks,
        "actual_off_host_storage": False, "real_acl_test": False,
        "real_elapsed_retention": False, "automatic_daily_backup": False,
        "actual_monthly_recovery": False,
    }

    def check(name: str, passed: bool) -> None:
        checks.append({"case": name, "pass": bool(passed)})

    active_snapshot: subprocess.Popen | None = None
    try:
        command(["docker", "image", "inspect", DB_IMAGE, "--format", "{{.Id}}"],
                phase="postgres_image_present")
        for kind, name in [("network", network),
                           ("container", source), ("container", restore),
                           *[("volume", vol) for vol in volumes]]:
            if docker_state(kind, name) is not False:
                raise RuntimeError("owned_docker_resource_collision")
        resources.append(("network", network))
        command(["docker", "network", "create", "--internal", network],
                phase="isolated_network")
        for volume in volumes:
            resources.append(("volume", volume))
            command(["docker", "volume", "create", "--label",
                     "codygallery.spike=sp09", volume], phase="owned_volume")
        for name, volume in ((source, volumes[0]), (restore, volumes[1])):
            resources.append(("container", name))
            command(["docker", "run", "-d", "--name", name,
                     "--network", network, "--restart", "no",
                     "--memory", "256m", "--pids-limit", "128",
                     "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
                     "-e", f"POSTGRES_USER={PASSWORD_USER}",
                     "-e", f"POSTGRES_DB={PASSWORD_USER}",
                     "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE],
                    phase="run_owned_pg")
            wait_ready(name, password)
            info = json.loads(command(["docker", "inspect", name],
                                      phase="inspect_owned_pg").decode())[0]
            label = "source" if name == source else "restore"
            check(label + "_port_unpublished",
                  not info["HostConfig"]["PortBindings"])
            check(label + "_internal_only",
                  list(info["NetworkSettings"]["Networks"]) == [network])

        with tempfile.TemporaryDirectory(prefix="cg-sp09-boundary-") as scratch:
            root = Path(scratch)
            storage = root / "store"
            storage.mkdir()
            frozen = root / "immutable-version-1"
            frozen.mkdir()
            live = root / "mutable-live"
            live.mkdir()
            for filename, data in SYNTHETIC_IMAGES.items():
                (frozen / filename).write_bytes(data)
                (live / filename).write_bytes(data)

            psql(source, password, WORKS_SQL, phase="create_snapshot_schema")
            expected_ids = populate_retention(source, password)
            original_rows = read_json(source, password, GET_ROWS)
            check("fixture_has_five_versioned_images",
                  len(original_rows) == 5 and all(row["image_sha256"] ==
                  sha256((frozen / row["image"]).read_bytes()) for row in original_rows))

            started = time.monotonic()
            active_snapshot, snapshot_id = snapshot_transaction(source, password)
            # 스냅샷을 고정한 뒤 별도 PostgreSQL 세션에서 변경을 커밋한다.
            new_bytes = b"synthetic-image-version-2"
            (live / "img1.bin").write_bytes(new_bytes)
            psql(source, password,
                 "UPDATE works SET state='hidden',"
                 f"image_sha256='{sha256(new_bytes)}' WHERE id=1;",
                 phase="concurrent_owned_writer_commit")
            concurrent_rows = read_json(source, password, GET_ROWS)
            check("concurrent_db_change_committed",
                  concurrent_rows[0]["state"] == "hidden" and
                  concurrent_rows[0]["image_sha256"] == sha256(new_bytes))

            dump = postgres(source, password, "pg_dump", "-U", PASSWORD_USER,
                            "-d", PASSWORD_USER, "-Fc", "--no-owner", "--no-acl",
                            f"--snapshot={snapshot_id}",
                            phase="pg_dump_exported_snapshot")
            close_snapshot(active_snapshot)
            active_snapshot = None
            report["snapshot_dump_bytes"] = len(dump)
            report["snapshot_dump_seconds"] = round(time.monotonic() - started, 3)

            # DB 스냅샷 이후 라이브 이미지를 읽으면 새로운 이미지와 섞인다.
            changed_images = {p.name: p.read_bytes() for p in live.iterdir()}
            check("racy_db_image_pair_rejected", storage_blocked(
                lambda: create_manifest(dump, original_rows, changed_images,
                                        BACKUP_GENERATION),
                "image_reference_digest_mismatch"))
            frozen_images = {p.name: p.read_bytes() for p in frozen.iterdir()}
            manifest = create_manifest(dump, original_rows, frozen_images,
                                       BACKUP_GENERATION)
            check("immutable_image_version_matches_snapshot",
                  manifest["db"]["rows_sha256"] != "" and
                  all(row["image_sha256"] == sha256(frozen_images[row["image"]])
                      for row in original_rows))

            for fault in ("denied_before_commit", "disk_full_after_image"):
                check("atomic_" + fault, storage_blocked(
                    lambda failure=fault: commit_backup(
                        storage, "failed-" + failure, manifest, dump,
                        original_rows, frozen_images, fault=failure),
                    "backup_storage_write_failed") and
                    not (storage / ("failed-" + fault)).exists() and
                    not list(storage.glob("staging-*")))
            unavailable = root / "detached-storage"
            check("unavailable_store_rejected", storage_blocked(
                lambda: commit_backup(unavailable, "case", manifest, dump,
                                      original_rows, frozen_images),
                "backup_storage_unavailable"))

            # 실제 Docker 읽기 전용 bind mount에서 쓰기를 시도한다. 운영 ACL이
            # 아닌 개발 PC에서의 파일시스템 권한 경계 확인이다.
            denied_write = subprocess.run(
                ["docker", "run", "--rm", "--network", "none",
                 "--read-only", "--user", "10001:10001",
                 "--mount", f"type=bind,source={storage.resolve()},target=/backup,readonly",
                 "--entrypoint", "sh", DB_IMAGE,
                 "-c", "touch /backup/forbidden"],
                capture_output=True, check=False, timeout=40,
            )
            local_readonly = (denied_write.returncode != 0
                              and (b"Read-only file system" in denied_write.stderr
                                   or b"Permission denied" in denied_write.stderr)
                              and not (storage / "forbidden").exists())
            check("actual_local_readonly_mount_rejects_write", local_readonly)
            report["actual_local_readonly_mount"] = local_readonly

            bundle = commit_backup(storage, "consistent-backup", manifest, dump,
                                   original_rows, frozen_images)
            check("atomic_bundle_complete",
                  bundle.is_dir() and (bundle / "manifest.json").is_file()
                  and len(list((bundle / "images").iterdir())) == 5)
            check("denied_read_blocks_restore", storage_blocked(
                lambda: read_backup(bundle, denied=True),
                "backup_storage_access_denied"))
            check("missing_bundle_blocks_restore", storage_blocked(
                lambda: read_backup(storage / "missing-backup"),
                "backup_storage_unavailable"))
            # 버킷 연결 단절에 해당하는 폴더 일시 분리를 모의한다.
            displaced = root / "temporarily-detached"
            bundle.rename(displaced)
            check("detached_store_blocks_restore", storage_blocked(
                lambda: read_backup(bundle), "backup_storage_unavailable"))
            displaced.rename(bundle)

            loaded_manifest, loaded_dump, loaded_images = read_backup(bundle)
            started_restore = time.monotonic()
            postgres(restore, password, "pg_restore", "-U", PASSWORD_USER,
                     "-d", PASSWORD_USER, "--no-owner", "--no-acl",
                     "--exit-on-error", data=loaded_dump,
                     phase="restore_snapshot_in_new_pg")
            restored_rows = read_json(restore, password, GET_ROWS)
            check("pg_restore_uses_prechange_consistent_snapshot",
                  restored_rows == original_rows and
                  restored_rows[0]["state"] == "visible")
            verify_manifest(loaded_manifest, loaded_dump, restored_rows,
                            loaded_images)
            check("restored_db_images_match_source_version", True)

            # 보관 정리는 백업에 포함된 합성 이벤트를 새 DB에 복원한 뒤 실행.
            before_ids = retention_ids(restore, password)
            check("restored_retention_fixture_complete", len(before_ids) == 17)
            psql(restore, password, retention_cleanup_sql(CLOCK),
                 phase="cleanup_restored_retention")
            after_ids = retention_ids(restore, password)
            expired = {group[0] for kind, group in expected_ids.items()
                       if kind in PERIODS}
            kept = {record for kind, group in expected_ids.items()
                    if kind in PERIODS for record in group[1:]}
            kept.update(expected_ids["unresolved"] + expected_ids["future"])
            check("retention_just_before_boundary_deleted",
                  expired.isdisjoint(after_ids))
            check("retention_exact_boundary_and_after_kept",
                  kept == set(after_ids) and len(after_ids) == 12)
            check("unresolved_report_retained",
                  expected_ids["unresolved"][0] in after_ids)
            check("future_event_retained",
                  expected_ids["future"][0] in after_ids)
            psql(restore, password, retention_cleanup_sql(CLOCK),
                 phase="idempotent_retention_cleanup")
            check("retention_cleanup_idempotent",
                  retention_ids(restore, password) == after_ids)
            calendar_year = psql(
                restore, password,
                "SELECT (TIMESTAMPTZ '2024-03-01T00:00:00+00:00' "
                "- INTERVAL '1 year')::date::text;",
                phase="leap_year_retention_check",
            ).decode()
            fixed_days = psql(
                restore, password,
                "SELECT (TIMESTAMPTZ '2024-03-01T00:00:00+00:00' "
                "- INTERVAL '365 days')::date::text;",
                phase="leap_year_fixed_days_comparison",
            ).decode()
            check("calendar_year_retention_leap_boundary",
                  calendar_year == "2023-03-01" and fixed_days == "2023-03-02")
            report["retention"] = {
                "virtual_now_utc": CLOCK.isoformat(), "before": len(before_ids),
                "after": len(after_ids), "expired": len(expired),
                "boundary_inclusive": True, "year_interval": "PostgreSQL 1 year",
            }

            events = [{"kind": "hide_work", "work_id": 1}]
            latest_seq = 105
            signed = sign_safety_record(events, latest_seq, signing_key)
            verify_safety_record(signed, signing_key, latest_seq)
            original_owners = read_json(restore, password, GET_OWNERS)
            original_blocks = read_json(restore, password, GET_BLOCKS)
            check("old_snapshot_publication_blocked", storage_blocked(
                lambda: build_public_candidate(
                    restored_rows, original_owners, original_blocks,
                    BACKUP_GENERATION, signed, signing_key,
                    required_safety_sequence=latest_seq,
                    last_public_generation=latest_seq - 1,
                    images=loaded_images), "hidden_work_reexposed"))
            psql(restore, password, reconcile_sql(events),
                 phase="reconcile_snapshot_safety")
            reconciled = read_json(restore, password, GET_ROWS)
            candidate = build_public_candidate(
                reconciled, original_owners, original_blocks,
                BACKUP_GENERATION, signed, signing_key,
                required_safety_sequence=latest_seq,
                last_public_generation=latest_seq - 1,
                images=loaded_images)
            check("concurrent_deletion_safety_reapplied",
                  candidate["works"] == [2, 3, 4, 5] and
                  "img1.bin" not in candidate["images"])
            check("concurrent_public_generation_advances",
                  candidate["generation"] > latest_seq)
            report["public_candidate"] = candidate
            report["restore_and_retention_seconds"] = round(
                time.monotonic() - started_restore, 3)

        report["temporary_storage_purged"] = not Path(scratch).exists()
        check("temporary_storage_deleted", report["temporary_storage_purged"])
        report["status"] = "PASS" if all(item["pass"] for item in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError,
            json.JSONDecodeError, RecoveryBlocked, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:72]
    finally:
        if active_snapshot is not None:
            active_snapshot.kill()
            active_snapshot.wait(timeout=10)
        removed = []
        for kind, name in reversed(resources):
            if docker_state(kind, name) is True:
                try:
                    if kind == "container":
                        command(["docker", "rm", "-f", "-v", name],
                                phase="remove_owned_container", timeout=25)
                    else:
                        command(["docker", kind, "rm", name],
                                phase="remove_owned_resource", timeout=25)
                except RuntimeError:
                    pass
            removed.append(docker_state(kind, name) is False)
        report["cleanup_confirmed"] = all(removed)
        if not report["cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
