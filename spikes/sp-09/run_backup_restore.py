"""SP-09: 일회용 PostgreSQL17 + 합성 이미지 백업·과거 복원·최신 안전 기록 재적용.

새 Docker 네트워크·컨테이너·명시적 볼륨만 생성한다. 실제 Neon/AWS와
운영 이미지·계정, 기존 컨테이너에는 접근하지 않는다. 실험 백업은 임시
디렉터리에 두고 수명 종료 시 삭제하며 원시 학생 데이터는 사용하지 않는다.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from safety_manifest import (
    RecoveryBlocked, build_public_candidate, create_manifest, reconcile_sql,
    seven_day_retention, sha256, sign_safety_record, verify_manifest,
    verify_safety_record,
)
from trusted_checkpoint import bootstrap, load


DB_IMAGE = "postgres:17-alpine"
PASSWORD_USER = "sp09"
BACKUP_GENERATION = 100
SAFETY_SEQUENCE = 104
PREVIOUS_PUBLIC_GENERATION = 103
URLS = {
    1: "https://synthetic.invalid/safe",
    2: "https://synthetic.invalid/hidden",
    3: "https://synthetic.invalid/deleted",
    4: "https://synthetic.invalid/account-removed",
    5: "https://synthetic.invalid/blocked",
}
SYNTHETIC_IMAGES = {
    f"img{index}.bin": (f"owned-synthetic-image-{index}".encode() * (index + 3))
    for index in range(1, 6)
}
WORKS_SQL = (
    "CREATE TABLE owners(id INTEGER PRIMARY KEY);"
    "CREATE TABLE works("
    "id INTEGER PRIMARY KEY,owner_id INTEGER NOT NULL REFERENCES owners(id) ON DELETE CASCADE,"
    "url_digest TEXT NOT NULL,image TEXT NOT NULL,image_sha256 TEXT NOT NULL,"
    "state TEXT NOT NULL"
    " CHECK (state IN ('visible','hidden')));"
    "CREATE TABLE url_blocks(url_digest TEXT PRIMARY KEY);"
    "INSERT INTO owners VALUES (1),(2);"
    + "".join(
        "INSERT INTO works(id,owner_id,url_digest,image,image_sha256,state)"
        f" VALUES ({index},{2 if index == 4 else 1},"
        f"'{sha256(URLS[index].encode())}','img{index}.bin',"
        f"'{sha256(SYNTHETIC_IMAGES[f'img{index}.bin'])}','visible');"
        for index in range(1, 6)
    )
)
GET_ROWS = (
    "SELECT COALESCE(json_agg(json_build_object("
    "'id',id,'owner_id',owner_id,'state',state,"
    "'url_digest',url_digest,'image',image,'image_sha256',image_sha256) "
    "ORDER BY id),'[]'::json) FROM works;"
)
GET_OWNERS = "SELECT COALESCE(json_agg(id ORDER BY id),'[]'::json) FROM owners;"
GET_BLOCKS = (
    "SELECT COALESCE(json_agg(url_digest ORDER BY url_digest),'[]'::json) FROM url_blocks;"
)


def command(args: list[str], *, phase: str, data: bytes | None = None,
            timeout: int = 60) -> bytes:
    """인자·민감 환경변수·프로세스 stderr를 출력하거나 증거에 저장하지 않는다."""
    try:
        response = subprocess.run(
            args, input=data, capture_output=True, timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{phase}_{type(exc).__name__}") from None
    if response.returncode != 0:
        raise RuntimeError(f"{phase}_exit_{response.returncode}")
    return response.stdout


def docker_state(kind: str, name: str) -> bool | None:
    try:
        response = subprocess.run(
            ["docker", kind, "inspect", name], capture_output=True,
            text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if response.returncode == 0:
        return True
    detail = (response.stdout + response.stderr).lower()
    if name.lower() in detail and (
        "no such" in detail or kind == "network" and "not found" in detail
    ):
        return False
    return None


def postgres(container: str, password: str, *args: str,
             data: bytes | None = None, phase: str = "pg") -> bytes:
    return command(
        ["docker", "exec", "-i", "-e", f"PGPASSWORD={password}",
         container, *args],
        phase=phase, data=data,
    )


def psql(container: str, password: str, sql: str, *, phase: str = "sql") -> bytes:
    return postgres(
        container, password, "psql", "-X", "-q", "-t", "-A",
        "-U", PASSWORD_USER, "-d", PASSWORD_USER, "-v", "ON_ERROR_STOP=1",
        "-f", "-", data=sql.encode("utf-8"), phase=phase,
    ).strip()


def read_json(container: str, password: str, query: str) -> list:
    return json.loads(psql(container, password, query, phase="read_synthetic").decode())


def wait_ready(container: str, password: str) -> None:
    for _ in range(60):
        result = subprocess.run(
            ["docker", "exec", "-i", "-e", f"PGPASSWORD={password}",
             container, "pg_isready", "-U", PASSWORD_USER, "-d", PASSWORD_USER],
            capture_output=True, check=False, timeout=8,
        )
        if result.returncode == 0:
            return
        time.sleep(0.3)
    raise RuntimeError("synthetic_db_ready_timeout")


def safety_events() -> list[dict]:
    return [
        {"kind": "hide_work", "work_id": 2},
        {"kind": "delete_work", "work_id": 3},
        {"kind": "delete_owner", "owner_id": 2},
        {"kind": "block_url", "url_digest": sha256(URLS[5].encode())},
    ]


def check_rejected(operation, expected: str) -> bool:
    try:
        operation()
    except RecoveryBlocked as exc:
        return str(exc) == expected
    return False


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    suffix = uuid4().hex[:12]
    network = "cg-sp09-net-" + suffix
    source = "cg-sp09-source-" + suffix
    restore = "cg-sp09-restore-" + suffix
    volumes = ["cg-sp09-vol-source-" + suffix,
               "cg-sp09-vol-restore-" + suffix]
    resources: list[tuple[str, str]] = []
    password = secrets.token_hex(24)
    signing_key = secrets.token_bytes(32)
    checks: list[dict] = []
    report: dict = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "development PC, disposable PG17/owned image bytes, virtual 7-day retention",
        "status": "IN_PROGRESS", "checks": checks,
        "actual_off_host_backup": False,
        "actual_automatic_daily_backup": False,
        "actual_monthly_recovery_schedule": False,
    }

    def check(name: str, result: bool) -> None:
        checks.append({"case": name, "pass": bool(result)})

    try:
        image_id = command(
            ["docker", "image", "inspect", DB_IMAGE, "--format", "{{.Id}}"],
            phase="image_presence",
        ).decode().strip()
        report["db_image_id"] = image_id
        for kind, name in [
            ("network", network), ("container", source),
            ("container", restore), *[("volume", volume) for volume in volumes],
        ]:
            if docker_state(kind, name) is not False:
                raise RuntimeError("owned_docker_resource_collision")

        resources.append(("network", network))
        command(["docker", "network", "create", "--internal", network],
                phase="create_network")
        for volume in volumes:
            resources.append(("volume", volume))
            command(
                ["docker", "volume", "create", "--label",
                 "codygallery.spike=sp09", volume],
                phase="create_owned_volume",
            )
        for container, volume in ((source, volumes[0]), (restore, volumes[1])):
            resources.append(("container", container))
            command(
                ["docker", "run", "-d", "--name", container,
                 "--network", network, "--restart", "no",
                 "--memory", "256m", "--pids-limit", "128",
                 "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
                 "-e", f"POSTGRES_USER={PASSWORD_USER}",
                 "-e", f"POSTGRES_DB={PASSWORD_USER}",
                 "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE],
                phase="start_disposable_pg",
            )
            wait_ready(container, password)
            metadata = json.loads(command(
                ["docker", "inspect", container], phase="check_disposable_pg",
            ).decode())[0]
            check(container.split("-")[2] + "_not_host_published",
                  not metadata["HostConfig"]["PortBindings"])
            check(container.split("-")[2] + "_only_owned_network",
                  list(metadata["NetworkSettings"]["Networks"]) == [network])

        with tempfile.TemporaryDirectory(prefix="cg-sp09-restore-") as scratch:
            root = Path(scratch)
            # 백업/최신 안전 기록은 Docker 볼륨 및 서로 다른 하위 위치에 둔다.
            backup = root / "backup"
            safety = root / "latest-safety-ledger"
            checkpoint = root / "trusted-checkpoint"
            backup.mkdir()
            safety.mkdir()
            checkpoint.mkdir()
            backup_images = backup / "images"
            backup_images.mkdir()
            started = time.monotonic()
            psql(source, password, WORKS_SQL, phase="create_owned_schema")
            snapshot_rows = read_json(source, password, GET_ROWS)
            check("owned_source_five_works", len(snapshot_rows) == 5)
            dump = postgres(
                source, password, "pg_dump", "-U", PASSWORD_USER,
                "-d", PASSWORD_USER, "-Fc", "--no-owner", "--no-acl",
                phase="pg_dump_disposable",
            )
            for name, data in SYNTHETIC_IMAGES.items():
                (backup_images / name).write_bytes(data)
            (backup / "database.dump").write_bytes(dump)
            manifest = create_manifest(
                dump, snapshot_rows, SYNTHETIC_IMAGES, BACKUP_GENERATION,
            )
            (backup / "manifest.json").write_bytes(
                json.dumps(manifest, sort_keys=True).encode(),
            )
            backup_seconds = time.monotonic() - started
            report["backup_bytes"] = len(dump)
            report["backup_seconds"] = round(backup_seconds, 3)
            report["backup_generation"] = BACKUP_GENERATION
            report["backup_sha256"] = sha256(dump)
            report["image_count"] = len(SYNTHETIC_IMAGES)

            # 백업 완료 후에만 발생한 안전 변경. 백업 밖의 최신 안전 저장소에
            # 서명된 기록을 남기고, 과거 백업에는 포함시키지 않는다.
            events = safety_events()
            record = sign_safety_record(events, SAFETY_SEQUENCE, signing_key)
            bootstrap(
                safety, checkpoint, signing_key, events,
                SAFETY_SEQUENCE, PREVIOUS_PUBLIC_GENERATION,
            )
            psql(source, password, reconcile_sql(events),
                 phase="apply_post_backup_safety_changes")
            current_rows = read_json(source, password, GET_ROWS)
            check("post_backup_safety_changes_applied", len(current_rows) == 3)

            read_manifest = json.loads((backup / "manifest.json").read_bytes())
            read_dump = (backup / "database.dump").read_bytes()
            read_images = {
                name: (backup_images / name).read_bytes()
                for name in SYNTHETIC_IMAGES
            }
            verify_manifest(read_manifest, read_dump, snapshot_rows, read_images)
            check("backup_manifest_db_and_images_consistent", True)
            check("backup_held_outside_docker_volumes",
                  backup.is_dir() and safety.is_dir()
                  and checkpoint.is_dir()
                  and backup.parent == safety.parent
                  and backup != safety and backup != checkpoint
                  and safety != checkpoint)
            checkpoint_record, checkpoint_generation = load(
                safety, checkpoint, signing_key,
                minimum_sequence=SAFETY_SEQUENCE,
                minimum_public_generation=PREVIOUS_PUBLIC_GENERATION,
            )
            check("independent_checkpoint_matches_signed_record",
                  checkpoint_record == record
                  and checkpoint_generation == PREVIOUS_PUBLIC_GENERATION)
            check("higher_trusted_floor_rejects_checkpoint_rollback", check_rejected(
                lambda: load(
                    safety, checkpoint, signing_key,
                    minimum_sequence=SAFETY_SEQUENCE + 1,
                    minimum_public_generation=PREVIOUS_PUBLIC_GENERATION,
                ), "checkpoint_rollback_detected"))

            # 손상/미확정 기록은 실제 복원 전에 검출하고 절대 공개하지 않는다.
            check("corrupted_pg_dump_blocks_recovery", check_rejected(
                lambda: verify_manifest(read_manifest, read_dump + b"bad",
                                        snapshot_rows, read_images),
                "backup_dump_mismatch",
            ))
            check("missing_image_blocks_recovery", check_rejected(
                lambda: verify_manifest(read_manifest, read_dump,
                                        snapshot_rows, {key: value for key, value
                                                        in read_images.items()
                                                        if key != "img5.bin"}),
                "image_manifest_mismatch",
            ))
            modified = dict(read_images)
            modified["img2.bin"] += b"tampered"
            check("tampered_image_blocks_recovery", check_rejected(
                lambda: verify_manifest(read_manifest, read_dump,
                                        snapshot_rows, modified),
                "image_checksum_mismatch",
            ))
            check("missing_latest_safety_record_blocks_recovery", check_rejected(
                lambda: verify_safety_record(None, signing_key, SAFETY_SEQUENCE),
                "safety_record_missing",
            ))
            check("stale_safety_record_blocks_recovery", check_rejected(
                lambda: verify_safety_record(
                    sign_safety_record(events, SAFETY_SEQUENCE - 1, signing_key),
                    signing_key, SAFETY_SEQUENCE,
                ),
                "safety_record_stale",
            ))
            changed_record = {**record, "events": [
                {**events[0], "work_id": 1}, *events[1:],
            ]}
            check("tampered_safety_record_blocks_recovery", check_rejected(
                lambda: verify_safety_record(changed_record, signing_key,
                                             SAFETY_SEQUENCE),
                "safety_signature_mismatch",
            ))

            started_restore = time.monotonic()
            postgres(
                restore, password, "pg_restore", "-U", PASSWORD_USER,
                "-d", PASSWORD_USER, "--no-owner", "--no-acl", "--exit-on-error",
                data=read_dump, phase="pg_restore_disposable",
            )
            before_rows = read_json(restore, password, GET_ROWS)
            check("actual_pg_restore_matches_backup_rows",
                  before_rows == snapshot_rows)
            verify_manifest(read_manifest, read_dump, before_rows, read_images)
            check("restore_verified_against_source_manifest", True)
            prior_owners = read_json(restore, password, GET_OWNERS)
            prior_blocked = read_json(restore, password, GET_BLOCKS)
            check("stale_backup_cannot_publish_without_reconcile", check_rejected(
                lambda: build_public_candidate(
                    before_rows, prior_owners, prior_blocked,
                    BACKUP_GENERATION, record, signing_key,
                    required_safety_sequence=SAFETY_SEQUENCE,
                    last_public_generation=PREVIOUS_PUBLIC_GENERATION,
                    images=read_images,
                ),
                "hidden_work_reexposed",
            ))

            # 최신 기록 서명과 high-water mark를 검증한 뒤 실제 복원 DB를 변경.
            verified, recovered_generation = load(
                safety, checkpoint, signing_key,
                minimum_sequence=SAFETY_SEQUENCE,
                minimum_public_generation=PREVIOUS_PUBLIC_GENERATION,
            )
            verify_safety_record(verified, signing_key, SAFETY_SEQUENCE)
            check("restoration_uses_trusted_public_generation_floor",
                  recovered_generation == PREVIOUS_PUBLIC_GENERATION)
            psql(restore, password, reconcile_sql(verified["events"]),
                 phase="reconcile_restored_db")
            restored_rows = read_json(restore, password, GET_ROWS)
            owners = read_json(restore, password, GET_OWNERS)
            blocks = read_json(restore, password, GET_BLOCKS)
            check("restored_rows_match_latest_safety_source",
                  restored_rows == current_rows)
            check("deleted_owner_and_work_absent",
                  2 not in owners and all(row["id"] not in (3, 4)
                                          for row in restored_rows))
            check("hidden_and_blocked_not_visible",
                  all(row["state"] != "visible" for row in restored_rows
                      if row["id"] in (2, 5))
                  and sha256(URLS[5].encode()) in blocks)
            candidate = build_public_candidate(
                restored_rows, owners, blocks, BACKUP_GENERATION,
                verified, signing_key,
                required_safety_sequence=SAFETY_SEQUENCE,
                last_public_generation=recovered_generation,
                images=read_images,
            )
            check("only_safe_work_and_image_publishable",
                  candidate["works"] == [1]
                  and candidate["images"] == ["img1.bin"])
            check("publication_generation_never_rolls_back",
                  candidate["generation"] > PREVIOUS_PUBLIC_GENERATION
                  and candidate["generation"] > SAFETY_SEQUENCE)
            report["public_candidate"] = candidate
            report["restored_work_count"] = len(restored_rows)
            report["restore_seconds"] = round(time.monotonic() - started_restore, 3)

            # 보관 경계는 실제 일주일을 기다리지 않는 가상 날짜 검증.
            now = datetime.now(timezone.utc).date()
            synthetic_days = [now - timedelta(days=offset)
                              for offset in range(10)]
            retention = seven_day_retention(synthetic_days, now)
            check("virtual_seven_day_retention_exact",
                  len(retention["keep"]) == 7
                  and len(retention["expire"]) == 3
                  and not retention["missing"])
            missing_day = seven_day_retention([now], now)
            check("missing_daily_backup_detected",
                  len(missing_day["missing"]) == 6)
            report["retention_simulation"] = {
                "kept": len(retention["keep"]),
                "expired": len(retention["expire"]),
                "missing_in_control": len(missing_day["missing"]),
            }
            # 안전 후보 파일은 최신 ledger 검증 후에만 별도 임시 위치에 쓴다.
            public_dir = root / "publication"
            public_dir.mkdir()
            (public_dir / "candidate.json").write_bytes(
                json.dumps(candidate, sort_keys=True).encode(),
            )
            for name in candidate["images"]:
                (public_dir / name).write_bytes(read_images[name])
            check("public_files_exclude_removed_images",
                  sorted(path.name for path in public_dir.iterdir())
                  == ["candidate.json", "img1.bin"])
        report["temporary_backup_purged_after_rehearsal"] = not Path(scratch).exists()
        check("transient_synthetic_backup_removed",
              report["temporary_backup_purged_after_rehearsal"])
        report["status"] = "PASS" if all(entry["pass"] for entry in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError,
            json.JSONDecodeError, RecoveryBlocked, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:72]
    finally:
        removed = []
        for kind, name in reversed(resources):
            if docker_state(kind, name) is True:
                try:
                    if kind == "container":
                        command(["docker", "rm", "-f", "-v", name],
                                phase="delete_owned_container", timeout=25)
                    else:
                        command(["docker", kind, "rm", name],
                                phase="delete_owned_resource", timeout=25)
                except RuntimeError:
                    pass
            removed.append(docker_state(kind, name) is False)
        report["cleanup_confirmed"] = all(removed)
        if not report["cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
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
