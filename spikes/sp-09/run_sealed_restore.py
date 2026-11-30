"""SP-09 실험: 인증 암호화된 합성 PG17 덤프·이미지를 다른 격리 DB에 복원.

백업 외부 보관·운영 데이터·영구 암호키를 만들지 않는다. 다른 Docker 내부망
컨테이너와 합성 이미지, 프로세스 메모리의 일회용 키만 사용한다.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from key_recovery import (
    rewrap_data_key, unwrap_data_key, wrap_data_key,
)
from run_backup_restore import (
    BACKUP_GENERATION, DB_IMAGE, GET_BLOCKS, GET_OWNERS, GET_ROWS,
    PASSWORD_USER, PREVIOUS_PUBLIC_GENERATION, SAFETY_SEQUENCE,
    SYNTHETIC_IMAGES, WORKS_SQL, command, docker_state, postgres, psql,
    read_json, safety_events, wait_ready,
)
from safety_manifest import (
    RecoveryBlocked, build_public_candidate, create_manifest, reconcile_sql,
    sha256, stable_bytes, verify_manifest,
)
from sealed_backup import open_sealed, seal
from trusted_checkpoint import bootstrap, load


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    suffix = uuid4().hex[:12]
    network = "cg-sp09-sealed-net-" + suffix
    source = "cg-sp09-sealed-source-" + suffix
    restore = "cg-sp09-sealed-restore-" + suffix
    volumes = ["cg-sp09-sealed-src-vol-" + suffix,
               "cg-sp09-sealed-dst-vol-" + suffix]
    password = secrets.token_hex(24)
    key_old, key_new, signing_key, recovery_key_old, recovery_key_new = (
        secrets.token_bytes(32) for _ in range(5)
    )
    resources: list[tuple[str, str]] = []
    checks: list[dict] = []
    result = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "IN_PROGRESS",
        "scope": "owned disposable PostgreSQL17 and synthetic image bytes",
        "checks": checks,
        "encryption": "AES-256-GCM",
        "key_lifetime": "process-only, test-only",
        "actual_offhost_storage": False,
        "production_key_escrow": False,
        "actual_scheduled_daily_backup": False,
    }

    def check(case: str, ok: bool) -> None:
        checks.append({"case": case, "pass": bool(ok)})

    def blocked(action, expected: str) -> bool:
        try:
            action()
        except RecoveryBlocked as exc:
            return str(exc) == expected
        return False

    try:
        command(["docker", "image", "inspect", DB_IMAGE, "--format", "{{.Id}}"],
                phase="sealed_pg_image_presence")
        for kind, name in [("network", network), ("container", source),
                           ("container", restore), *[("volume", v) for v in volumes]]:
            if docker_state(kind, name) is not False:
                raise RuntimeError("owned_docker_resource_collision")

        resources.append(("network", network))
        command(["docker", "network", "create", "--internal", network],
                phase="create_owned_network")
        for volume in volumes:
            resources.append(("volume", volume))
            command(["docker", "volume", "create", "--label",
                     "codygallery.spike=sp09", volume],
                    phase="create_owned_volume")
        for name, volume in ((source, volumes[0]), (restore, volumes[1])):
            resources.append(("container", name))
            command([
                "docker", "run", "-d", "--name", name, "--network", network,
                "--restart", "no", "--memory", "256m", "--pids-limit", "128",
                "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
                "-e", f"POSTGRES_USER={PASSWORD_USER}",
                "-e", f"POSTGRES_DB={PASSWORD_USER}",
                "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE,
            ], phase="start_owned_pg")
            wait_ready(name, password)
            inspected = json.loads(command(
                ["docker", "inspect", name], phase="inspect_owned_pg",
            ).decode())[0]
            check(("source" if name == source else "restore") + "_isolated",
                  not inspected["HostConfig"]["PortBindings"]
                  and list(inspected["NetworkSettings"]["Networks"]) == [network])

        with tempfile.TemporaryDirectory(prefix="cg-sp09-sealed-") as temp:
            root = Path(temp)
            storage = root / "encrypted-backups"
            recovery_vault = root / "wrapped-recovery-keys"
            ledger = root / "safety-ledger"
            anchor = root / "trusted-checkpoint"
            for directory in (storage, recovery_vault, ledger, anchor):
                directory.mkdir()

            psql(source, password, WORKS_SQL, phase="seed_synthetic_source")
            source_rows = read_json(source, password, GET_ROWS)
            started = time.monotonic()
            dump = postgres(source, password, "pg_dump", "-U", PASSWORD_USER,
                            "-d", PASSWORD_USER, "-Fc", "--no-owner", "--no-acl",
                            phase="dump_synthetic_pg")
            manifest = create_manifest(
                dump, source_rows, SYNTHETIC_IMAGES, BACKUP_GENERATION,
            )
            old_blob = seal(manifest, dump, source_rows, SYNTHETIC_IMAGES,
                            key_id="sp09-ephemeral-v1", key=key_old)
            old_path = storage / "backup-v1.aead"
            old_path.write_bytes(old_blob)
            check("encrypted_backup_written_only",
                  [p.name for p in storage.iterdir()] == ["backup-v1.aead"]
                  and b"owned-synthetic-image" not in old_path.read_bytes()
                  and dump not in old_path.read_bytes())
            result["encrypted_backup_bytes"] = len(old_blob)
            result["plaintext_dump_bytes"] = len(dump)
            result["encrypt_backup_seconds"] = round(time.monotonic() - started, 3)
            result["sealed_archive_sha256"] = sha256(old_blob)

            # 정상 키 교체: 새 파일은 새 키로 생성하되 과거 파일 복구에는
            # 이전 키가 반드시 남아 있어야 한다.
            new_blob = seal(manifest, dump, source_rows, SYNTHETIC_IMAGES,
                            key_id="sp09-ephemeral-v2", key=key_new)
            (storage / "backup-v2.aead").write_bytes(new_blob)
            ring = {
                "sp09-ephemeral-v1": key_old,
                "sp09-ephemeral-v2": key_new,
            }
            check("key_rotation_retains_old_and_new_backups",
                  open_sealed(old_blob, ring)[1] == dump
                  and open_sealed(new_blob, ring)[1] == dump)
            check("lost_old_key_blocks_old_backup", blocked(
                lambda: open_sealed(old_blob, {"sp09-ephemeral-v2": key_new}),
                "encryption_key_unavailable"))
            check("wrong_key_blocks_decryption", blocked(
                lambda: open_sealed(old_blob,
                                    {"sp09-ephemeral-v1": key_new}),
                "sealed_authentication_failed"))
            # JSON 인코딩의 ciphertext 문자를 바꾼 뒤 암호 태그 확인.
            data = json.loads(old_blob)
            altered = bytearray(base64.b64decode(data["ciphertext"]))
            altered[0] ^= 1
            data["ciphertext"] = base64.b64encode(altered).decode("ascii")
            check("tampered_encrypted_backup_rejected", blocked(
                lambda: open_sealed(stable_bytes(data), ring),
                "sealed_authentication_failed"))

            # DEK를 암호문 저장소에 넣지 않고 별도 래핑 파일에 보관한다.
            # 구 KEK를 알고 있을 때만 신 KEK로 다시 감쌀 수 있다.
            wrapped_old = wrap_data_key(
                key_old, data_key_id="sp09-ephemeral-v1",
                backup_sha256=sha256(old_blob),
                recovery_key=recovery_key_old,
                recovery_key_id="sp09-recovery-v1",
            )
            (recovery_vault / "keywrap-v1.json").write_bytes(wrapped_old)
            wrapped_new = rewrap_data_key(
                wrapped_old, old_recovery_keys={"sp09-recovery-v1": recovery_key_old},
                new_recovery_key=recovery_key_new,
                new_recovery_key_id="sp09-recovery-v2",
                expected_data_key_id="sp09-ephemeral-v1",
                expected_backup_sha256=sha256(old_blob),
            )
            (recovery_vault / "keywrap-v2.json").write_bytes(wrapped_new)
            check("wrapped_key_persisted_outside_encrypted_backup",
                  sorted(path.name for path in recovery_vault.iterdir())
                  == ["keywrap-v1.json", "keywrap-v2.json"]
                  and all(
                      key_old not in path.read_bytes()
                      and recovery_key_old not in path.read_bytes()
                      and recovery_key_new not in path.read_bytes()
                      for path in recovery_vault.iterdir()
                  ))
            check("retired_kek_does_not_unlock_rotated_document", blocked(
                lambda: unwrap_data_key(
                    wrapped_new,
                    recovery_keys={"sp09-recovery-v1": recovery_key_old},
                    expected_data_key_id="sp09-ephemeral-v1",
                    expected_backup_sha256=sha256(old_blob),
                ), "recovery_key_unavailable"))
            check("wrong_new_kek_blocks_old_archive_recovery", blocked(
                lambda: unwrap_data_key(
                    wrapped_new,
                    recovery_keys={"sp09-recovery-v2": recovery_key_old},
                    expected_data_key_id="sp09-ephemeral-v1",
                    expected_backup_sha256=sha256(old_blob),
                ), "recovery_key_authentication_failed"))
            # 구 래핑 파일이 남으면 구 KEK를 되찾은 주체가 여전히 해독 가능하다.
            # 새 래핑 문서를 검증한 뒤 실험에서 만든 구 래핑 파일만 폐기한다.
            (recovery_vault / "keywrap-v1.json").unlink()
            check("retired_wrapping_document_removed",
                  sorted(path.name for path in recovery_vault.iterdir())
                  == ["keywrap-v2.json"])
            # 기존 DEK 참조를 제거하고 복구 문서에서 재구성한 키로만 복원.
            ring.pop("sp09-ephemeral-v1")
            key_old = b""
            recovered_key = unwrap_data_key(
                (recovery_vault / "keywrap-v2.json").read_bytes(),
                recovery_keys={"sp09-recovery-v2": recovery_key_new},
                expected_data_key_id="sp09-ephemeral-v1",
                expected_backup_sha256=sha256(old_path.read_bytes()),
            )
            check("rotated_recovery_key_restores_existing_data_key",
                  len(recovered_key) == 32
                  and open_sealed(old_blob, {"sp09-ephemeral-v1": recovered_key})[1]
                  == dump)

            # plaintext 백업/이미지를 만들지 않고 암호문에서 메모리로 복원.
            expected_manifest_hash = sha256(stable_bytes(manifest))
            loaded_manifest, loaded_dump, loaded_images = open_sealed(
                old_path.read_bytes(), {"sp09-ephemeral-v1": recovered_key},
                expected_manifest_sha256=expected_manifest_hash,
            )
            check("pre_restore_aead_manifest_authenticated",
                  loaded_manifest == manifest and loaded_dump == dump
                  and loaded_images == SYNTHETIC_IMAGES)
            events = safety_events()
            bootstrap(ledger, anchor, signing_key, events,
                      SAFETY_SEQUENCE, PREVIOUS_PUBLIC_GENERATION)
            psql(source, password, reconcile_sql(events),
                 phase="apply_post_backup_safety")
            latest_rows = read_json(source, password, GET_ROWS)

            restore_started = time.monotonic()
            postgres(restore, password, "pg_restore", "-U", PASSWORD_USER,
                     "-d", PASSWORD_USER, "--no-owner", "--no-acl",
                     "--exit-on-error", data=loaded_dump,
                     phase="restore_decrypted_pg")
            restored_before = read_json(restore, password, GET_ROWS)
            check("actual_pg_restore_matches_authenticated_snapshot",
                  restored_before == source_rows)
            verify_manifest(
                loaded_manifest, loaded_dump, restored_before, loaded_images,
            )
            check("restored_database_image_sha_matches", True)
            record, trusted_generation = load(
                ledger, anchor, signing_key,
                minimum_sequence=SAFETY_SEQUENCE,
                minimum_public_generation=PREVIOUS_PUBLIC_GENERATION,
            )
            check("stale_encrypted_backup_not_directly_publishable", blocked(
                lambda: build_public_candidate(
                    restored_before, read_json(restore, password, GET_OWNERS),
                    read_json(restore, password, GET_BLOCKS), BACKUP_GENERATION,
                    record, signing_key, required_safety_sequence=SAFETY_SEQUENCE,
                    last_public_generation=trusted_generation,
                    images=loaded_images,
                ), "hidden_work_reexposed"))
            psql(restore, password, reconcile_sql(record["events"]),
                 phase="reapply_latest_safety")
            after = read_json(restore, password, GET_ROWS)
            public = build_public_candidate(
                after, read_json(restore, password, GET_OWNERS),
                read_json(restore, password, GET_BLOCKS),
                BACKUP_GENERATION, record, signing_key,
                required_safety_sequence=SAFETY_SEQUENCE,
                last_public_generation=trusted_generation,
                images=loaded_images,
            )
            check("latest_erasures_and_blocks_hold_after_decryption",
                  after == latest_rows and public["works"] == [1]
                  and public["images"] == ["img1.bin"]
                  and public["generation"] == 105)
            check("encrypted_only_files_present_on_storage",
                  sorted(p.name for p in storage.iterdir())
                  == ["backup-v1.aead", "backup-v2.aead"])
            result["restore_decrypt_seconds"] = round(
                time.monotonic() - restore_started, 3,
            )
            result["public_candidate"] = public
        check("owned_temporary_backup_purged", not Path(temp).exists())
        result["status"] = "PASS" if all(x["pass"] for x in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, TypeError, KeyError,
            RecoveryBlocked, subprocess.TimeoutExpired) as exc:
        result["status"] = "FAIL"
        result["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:70]
    finally:
        cleaned = []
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
            cleaned.append(docker_state(kind, name) is False)
        result["cleanup_confirmed"] = all(cleaned)
        if not result["cleanup_confirmed"]:
            result["status"] = "FAIL_CLEANUP"
        result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = run(args.output)
    print(json.dumps({
        "status": report["status"],
        "passed": sum(entry["pass"] for entry in report["checks"]),
        "total": len(report["checks"]),
        "cleanup_confirmed": report["cleanup_confirmed"],
        "failure_code": report.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
