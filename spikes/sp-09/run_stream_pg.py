"""SP-09 합성 PG17 custom dump를 메모리 전체 적재 없이 암호화·복원.

pg_dump stdout → 청크 AES-GCM 암호문 파일 → 복호화 → 새 pg_restore stdin.
세션별 소유 Docker 자원과 임시 폴더만 사용하며 기존 서비스를 변경하지 않는다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from key_recovery import unwrap_data_key, wrap_data_key
from run_backup_restore import (
    BACKUP_GENERATION, DB_IMAGE, GET_BLOCKS, GET_OWNERS, GET_ROWS,
    PASSWORD_USER, PREVIOUS_PUBLIC_GENERATION, SAFETY_SEQUENCE,
    SYNTHETIC_IMAGES, WORKS_SQL, command, docker_state, psql, read_json,
    safety_events, wait_ready,
)
from safety_manifest import (
    RecoveryBlocked, build_public_candidate, reconcile_sql, sha256,
)
from stream_backup import decrypt_stream, encrypt_stream
from trusted_checkpoint import bootstrap, load


PAYLOAD_ROWS = 135000
PAYLOAD_BYTES = PAYLOAD_ROWS * 32
LABEL = "sp09-owned-pg17-stream"
KEY_ID = "sp09-stream-dek-v1"
RECOVERY_ID = "sp09-stream-kek-v1"


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _spawn_owned_pg(args: list[str], *, output: str) -> subprocess.Popen:
    return subprocess.Popen(
        args, stdin=subprocess.PIPE if output == "stdin" else subprocess.DEVNULL,
        stdout=subprocess.PIPE if output == "stdout" else subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _finish_process(process: subprocess.Popen, *, phase: str) -> None:
    try:
        if process.wait(timeout=90) != 0:
            raise RuntimeError(phase + "_nonzero")
    except subprocess.TimeoutExpired:
        raise RuntimeError(phase + "_timeout") from None


def _terminate(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.kill()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    suffix = uuid4().hex[:12]
    network = "cg-sp09-stream-net-" + suffix
    source = "cg-sp09-stream-source-" + suffix
    restore = "cg-sp09-stream-restore-" + suffix
    volumes = ("cg-sp09-stream-src-" + suffix, "cg-sp09-stream-dst-" + suffix)
    password = secrets.token_hex(24)
    key = secrets.token_bytes(32)
    kek = secrets.token_bytes(32)
    signing = secrets.token_bytes(32)
    resources: list[tuple[str, str]] = []
    checks: list[dict] = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "IN_PROGRESS", "checks": checks,
        "scope": "disposable local PG17, generated random synthetic payload and images",
        "actual_offhost_backup": False, "production_key_storage": False,
        "operational_restore": False, "encrypted_stream_format": "AES-256-GCM-CHUNKED",
    }

    def check(case: str, outcome: bool) -> None:
        checks.append({"case": case, "pass": bool(outcome)})

    try:
        command(["docker", "image", "inspect", DB_IMAGE, "--format", "{{.Id}}"],
                phase="pg_image_presence")
        for kind, name in [
            ("network", network), ("container", source), ("container", restore),
            *[("volume", volume) for volume in volumes],
        ]:
            if docker_state(kind, name) is not False:
                raise RuntimeError("owned_docker_collision")
        resources.append(("network", network))
        command(["docker", "network", "create", "--internal", network],
                phase="create_stream_network")
        for volume in volumes:
            resources.append(("volume", volume))
            command(["docker", "volume", "create",
                     "--label", "codygallery.spike=sp09", volume],
                    phase="create_stream_volume")
        for name, volume in ((source, volumes[0]), (restore, volumes[1])):
            resources.append(("container", name))
            command([
                "docker", "run", "-d", "--name", name,
                "--network", network, "--restart", "no",
                "--memory", "256m", "--pids-limit", "128",
                "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
                "-e", f"POSTGRES_USER={PASSWORD_USER}",
                "-e", f"POSTGRES_DB={PASSWORD_USER}",
                "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE,
            ], phase="start_owned_pg")
            wait_ready(name, password)
            metadata = json.loads(command(
                ["docker", "inspect", name], phase="inspect_owned_pg",
            ).decode())[0]
            check(("source" if name == source else "restore") + "_private",
                  not metadata["HostConfig"]["PortBindings"]
                  and list(metadata["NetworkSettings"]["Networks"]) == [network])
        psql(source, password, WORKS_SQL, phase="setup_owned_works")
        psql(source, password, (
            "CREATE TABLE synthetic_payload(id BIGSERIAL PRIMARY KEY, body BYTEA NOT NULL);"
            "INSERT INTO synthetic_payload(body) "
            "SELECT decode(md5(random()::text)||md5(random()::text), 'hex') "
            f"FROM generate_series(1,{PAYLOAD_ROWS});"
        ), phase="create_large_owned_fixture")
        original_rows = read_json(source, password, GET_ROWS)
        fixture_count = psql(
            source, password,
            "SELECT count(*)::text||'|'||sum(octet_length(body))::text "
            "FROM synthetic_payload;", phase="verify_owned_fixture",
        ).decode()
        check("synthetic_pg_payload_generated",
              fixture_count == f"{PAYLOAD_ROWS}|{PAYLOAD_BYTES}")

        with tempfile.TemporaryDirectory(prefix="cg-sp09-stream-") as scratch:
            root = Path(scratch)
            backup_dir = root / "encrypted-only"
            vault = root / "wrapped-dek"
            ledger = root / "latest-safety"
            checkpoint = root / "trusted-anchor"
            for directory in (backup_dir, vault, ledger, checkpoint):
                directory.mkdir()
            encrypted_path = backup_dir / "pg17.dump.aead"
            started = time.monotonic()
            dump_process = _spawn_owned_pg([
                "docker", "exec", "-i", "-e", f"PGPASSWORD={password}",
                source, "pg_dump", "-U", PASSWORD_USER,
                "-d", PASSWORD_USER, "-Fc", "--no-owner", "--no-acl",
            ], output="stdout")
            try:
                with encrypted_path.open("xb") as destination:
                    saved = encrypt_stream(
                        dump_process.stdout, destination,
                        key=key, key_id=KEY_ID, label=LABEL,
                        chunk_bytes=256 * 1024,
                    )
                dump_process.stdout.close()
                _finish_process(dump_process, phase="pg_dump")
            finally:
                _terminate(dump_process)
            check("actual_pg_dump_stream_multiple_chunks", saved["chunks"] >= 4)
            check("raw_dump_not_saved_in_backup_directory",
                  sorted(item.name for item in backup_dir.iterdir())
                  == ["pg17.dump.aead"])
            report["pg_dump_plain_bytes"] = saved["plaintext_bytes"]
            report["encrypted_archive_bytes"] = encrypted_path.stat().st_size
            report["stream_chunks"] = saved["chunks"]
            report["dump_and_encrypt_seconds"] = round(time.monotonic() - started, 3)
            report["dump_plain_sha256"] = saved["plaintext_sha256"]
            encrypted_sha = _hash_file(encrypted_path)
            wrapped = wrap_data_key(
                key, data_key_id=KEY_ID, backup_sha256=encrypted_sha,
                recovery_key=kek, recovery_key_id=RECOVERY_ID,
            )
            (vault / "data-key.json").write_bytes(wrapped)
            check("wrapped_dek_not_in_backup_file",
                  sorted(item.name for item in vault.iterdir()) == ["data-key.json"])

            events = safety_events()
            bootstrap(ledger, checkpoint, signing, events,
                      SAFETY_SEQUENCE, PREVIOUS_PUBLIC_GENERATION)
            psql(source, password, reconcile_sql(events),
                 phase="apply_post_dump_safety")
            current_rows = read_json(source, password, GET_ROWS)
            recovered_key = unwrap_data_key(
                (vault / "data-key.json").read_bytes(),
                recovery_keys={RECOVERY_ID: kek},
                expected_data_key_id=KEY_ID,
                expected_backup_sha256=_hash_file(encrypted_path),
            )
            key = b""
            started_restore = time.monotonic()
            restore_process = _spawn_owned_pg([
                "docker", "exec", "-i", "-e", f"PGPASSWORD={password}",
                restore, "pg_restore", "-U", PASSWORD_USER, "-d", PASSWORD_USER,
                "--no-owner", "--no-acl", "--exit-on-error",
            ], output="stdin")
            try:
                with encrypted_path.open("rb") as reader:
                    loaded = decrypt_stream(
                        reader, restore_process.stdin,
                        keyring={KEY_ID: recovered_key}, expected_label=LABEL,
                        expected_header_sha256=saved["header_sha256"],
                    )
                restore_process.stdin.close()
                _finish_process(restore_process, phase="pg_restore")
            finally:
                _terminate(restore_process)
            check("complete_authenticated_stream_before_restore_success",
                  loaded == saved)
            rows = read_json(restore, password, GET_ROWS)
            check("restored_snapshot_matches_source_rows", rows == original_rows)
            restored_payload = psql(
                restore, password,
                "SELECT count(*)::text||'|'||sum(octet_length(body))::text "
                "FROM synthetic_payload;", phase="check_large_payload_restore",
            ).decode()
            check("large_synthetic_payload_restored",
                  restored_payload == fixture_count)
            check("image_bytes_match_restored_rows",
                  all(
                      row["image_sha256"] ==
                      sha256(SYNTHETIC_IMAGES[row["image"]])
                      for row in rows
                  ))
            verified, prior_generation = load(
                ledger, checkpoint, signing,
                minimum_sequence=SAFETY_SEQUENCE,
                minimum_public_generation=PREVIOUS_PUBLIC_GENERATION,
            )
            try:
                build_public_candidate(
                    rows, read_json(restore, password, GET_OWNERS),
                    read_json(restore, password, GET_BLOCKS),
                    BACKUP_GENERATION, verified, signing,
                    required_safety_sequence=SAFETY_SEQUENCE,
                    last_public_generation=prior_generation,
                    images=SYNTHETIC_IMAGES,
                )
            except RecoveryBlocked as exc:
                check("stale_restore_never_published", str(exc) == "hidden_work_reexposed")
            else:
                check("stale_restore_never_published", False)
            psql(restore, password, reconcile_sql(verified["events"]),
                 phase="reconcile_latest_safety")
            after_rows = read_json(restore, password, GET_ROWS)
            public = build_public_candidate(
                after_rows, read_json(restore, password, GET_OWNERS),
                read_json(restore, password, GET_BLOCKS),
                BACKUP_GENERATION, verified, signing,
                required_safety_sequence=SAFETY_SEQUENCE,
                last_public_generation=prior_generation,
                images=SYNTHETIC_IMAGES,
            )
            check("latest_safety_only_allows_one_work",
                  after_rows == current_rows
                  and public["works"] == [1]
                  and public["images"] == ["img1.bin"]
                  and public["generation"] == 105)
            report["public_candidate"] = public
            report["decrypt_and_restore_seconds"] = round(
                time.monotonic() - started_restore, 3,
            )
        check("temporary_cipher_and_wrapped_key_purged", not Path(scratch).exists())
        report["status"] = "PASS" if all(row["pass"] for row in checks) else "FAIL"
    except (OSError, ValueError, RuntimeError, RecoveryBlocked,
            subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:70]
    finally:
        removed = []
        for kind, name in reversed(resources):
            if docker_state(kind, name) is True:
                try:
                    if kind == "container":
                        command(["docker", "rm", "-f", "-v", name],
                                phase="delete_owned_pg", timeout=25)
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
        "passed": sum(entry["pass"] for entry in result["checks"]),
        "total": len(result["checks"]),
        "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
