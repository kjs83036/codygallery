"""SP-09: 개발 PC 합성 PostgreSQL 백업을 소유한 별도 SSH 호스트에서 왕복 검증.

외부 호스트의 사용자 홈에 무작위 이름으로 생성한 일회용 경로만 읽고 쓴다.
기존 서비스·DB·이미지·SSH 설정·방화벽·클라우드 자원은 변경하지 않는다.
실험 후 원격 임시 파일과 로컬 Docker 리소스를 모두 정리한다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from boundary_contract import commit_backup, read_backup
from run_backup_restore import (
    BACKUP_GENERATION, DB_IMAGE, GET_BLOCKS, GET_OWNERS, GET_ROWS,
    PASSWORD_USER, PREVIOUS_PUBLIC_GENERATION, SAFETY_SEQUENCE, SYNTHETIC_IMAGES,
    WORKS_SQL, command, docker_state, postgres, psql, read_json, safety_events,
    wait_ready,
)
from safety_manifest import (
    RecoveryBlocked, build_public_candidate, create_manifest, reconcile_sql,
    sha256, sign_safety_record, stable_bytes, verify_manifest,
    verify_safety_record,
)


def attempt(argv: list[str], label: str, *, timeout: int = 40,
            accept_failure: bool = False) -> bytes | bool:
    try:
        process = subprocess.run(argv, capture_output=True, timeout=timeout,
                                 check=False)
    except (OSError, subprocess.TimeoutExpired):
        if accept_failure:
            return False
        raise RuntimeError(f"{label}_unavailable") from None
    if accept_failure:
        return process.returncode != 0
    if process.returncode != 0:
        raise RuntimeError(f"{label}_exit_{process.returncode}")
    return process.stdout


def run(output: Path, host: str, user: str, key: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    # 대상의 사용자·주소는 호출자가 기존에 검증한 SSH 호스트로만 지정한다.
    if not key.is_file() or not host or not user or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-"
        for ch in host
    ) or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
             for ch in user):
        raise ValueError("invalid_ssh_target")
    suffix = uuid4().hex[:12]
    remote_dir = f"cg-sp09-offhost-{suffix}"
    network = f"cg-sp09-remote-net-{suffix}"
    source = f"cg-sp09-remote-source-{suffix}"
    restore = f"cg-sp09-remote-restore-{suffix}"
    volumes = [f"cg-sp09-remote-vol-src-{suffix}",
               f"cg-sp09-remote-vol-restore-{suffix}"]
    resources: list[tuple[str, str]] = []
    remote_created = False
    remote_removed = False
    checks: list[dict] = []
    password = secrets.token_hex(24)
    key_bytes = secrets.token_bytes(32)
    target = f"{user}@{host}"
    ssh_base = ["ssh", "-i", str(key), "-o", "BatchMode=yes", "-o",
                "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8"]
    scp_base = ["scp", "-i", str(key), "-o", "BatchMode=yes", "-o",
                "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8"]
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "IN_PROGRESS", "scope": "owned synthetic data, disposable PG17, SSH remote owned home directory",
        "checks": checks, "off_host_transfer": False,
        "separate_durable_backup_provider": False,
        "actual_scheduled_daily_backup": False,
        "monthly_recovery_automation": False,
    }

    def check(name: str, passed: bool) -> None:
        checks.append({"case": name, "pass": bool(passed)})

    def remote(shell: str, *, failure: bool = False) -> bytes | bool:
        return attempt([*ssh_base, target, shell], "remote_ssh",
                       accept_failure=failure)

    def get(remote_path: str, local: Path, *, failure: bool = False) -> bytes | bool:
        return attempt([*scp_base, "-r", f"{target}:{remote_path}", str(local)],
                       "remote_scp_get", timeout=60, accept_failure=failure)

    try:
        attempt(["docker", "image", "inspect", DB_IMAGE, "--format", "{{.Id}}"],
                "postgres_image_present")
        for kind, name in [("network", network), ("container", source),
                           ("container", restore), *[("volume", v) for v in volumes]]:
            if docker_state(kind, name) is not False:
                raise RuntimeError("owned_resource_collision")

        # 원격 대상은 접근 가능한지 먼저 읽기 전용 조회하고 별도 홈 경로만 생성.
        remote_uid = remote("id -u")
        if not isinstance(remote_uid, bytes) or not remote_uid.strip().isdigit():
            raise RuntimeError("remote_identity_invalid")
        remote(f"umask 077; mkdir -m 700 -- {remote_dir}; test -d {remote_dir}")
        remote_created = True
        check("remote_owned_directory_mode_700",
              remote(f"stat -c %a -- {remote_dir}").strip() == b"700")

        resources.append(("network", network))
        command(["docker", "network", "create", "--internal", network],
                phase="owned_network_create")
        for name in volumes:
            resources.append(("volume", name))
            command(["docker", "volume", "create", "--label",
                     "codygallery.spike=sp09", name], phase="owned_volume_create")
        for name, volume in ((source, volumes[0]), (restore, volumes[1])):
            resources.append(("container", name))
            command(["docker", "run", "-d", "--name", name, "--network", network,
                     "--restart", "no", "--memory", "256m", "--pids-limit", "128",
                     "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
                     "-e", f"POSTGRES_USER={PASSWORD_USER}",
                     "-e", f"POSTGRES_DB={PASSWORD_USER}",
                     "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE],
                    phase="owned_pg_start")
            wait_ready(name, password)
            inspect = json.loads(command(["docker", "inspect", name],
                                         phase="owned_pg_inspect").decode())[0]
            check(("source" if name == source else "restore") + "_isolated_pg",
                  not inspect["HostConfig"]["PortBindings"] and
                  list(inspect["NetworkSettings"]["Networks"]) == [network])

        with tempfile.TemporaryDirectory(prefix="cg-sp09-offhost-") as temp:
            root = Path(temp)
            psql(source, password, WORKS_SQL, phase="owned_schema")
            original = read_json(source, password, GET_ROWS)
            started = time.monotonic()
            archive = postgres(source, password, "pg_dump", "-U", PASSWORD_USER,
                               "-d", PASSWORD_USER, "-Fc", "--no-owner", "--no-acl",
                               phase="owned_pg_dump")
            manifest = create_manifest(archive, original, SYNTHETIC_IMAGES,
                                       BACKUP_GENERATION)
            committed = commit_backup(root, "bundle", manifest, archive, original,
                                      SYNTHETIC_IMAGES)
            report["archive_bytes"] = len(archive)
            report["archive_sha256"] = sha256(archive)
            report["local_backup_seconds"] = round(time.monotonic() - started, 3)

            # 백업 이후 안전 변경: 원본 DB와 별도 임시 서명 기록으로 최신 상태 증명.
            events = safety_events()
            signed = sign_safety_record(events, SAFETY_SEQUENCE, key_bytes)
            psql(source, password, reconcile_sql(events),
                 phase="owned_post_backup_safety")
            expected_rows = read_json(source, password, GET_ROWS)

            attempt([*scp_base, "-r", str(committed),
                     f"{target}:{remote_dir}/bundle"],
                    "remote_scp_put", timeout=60)
            check("remote_backup_directory_private",
                  remote(f"chmod 700 -- {remote_dir}/bundle {remote_dir}/bundle/images; "
                         f"chmod 600 -- {remote_dir}/bundle/database.dump "
                         f"{remote_dir}/bundle/manifest.json {remote_dir}/bundle/images/*.bin; "
                         f"stat -c %a -- {remote_dir}/bundle/database.dump").strip()
                  == b"600")
            check("offhost_backup_present",
                  remote(f"test -f {remote_dir}/bundle/database.dump && "
                         f"test -f {remote_dir}/bundle/manifest.json && "
                         f"test -f {remote_dir}/bundle/images/img5.bin") == b"")
            report["off_host_transfer"] = True

            # 실제 원격 파일 접근 거부·경로 단절을 주입해 다운로드 거부를 확인.
            remote(f"chmod 000 -- {remote_dir}/bundle")
            try:
                check("remote_read_permission_denied",
                      get(f"{remote_dir}/bundle", root / "denied", failure=True)
                      is True)
            finally:
                remote(f"chmod 700 -- {remote_dir}/bundle")
            remote(f"mv -- {remote_dir}/bundle {remote_dir}/temporarily-detached")
            try:
                check("remote_storage_disconnected_blocks_read",
                      get(f"{remote_dir}/bundle", root / "missing", failure=True)
                      is True)
            finally:
                remote(f"mv -- {remote_dir}/temporarily-detached {remote_dir}/bundle")

            received = root / "received"
            received.mkdir()
            started = time.monotonic()
            get(f"{remote_dir}/bundle", received)
            loaded_manifest, loaded_archive, loaded_images = read_backup(received / "bundle")
            check("remote_manifest_matches_local_trust_anchor",
                  sha256(stable_bytes(loaded_manifest)) == sha256(stable_bytes(manifest)))
            if not checks[-1]["pass"]:
                raise RecoveryBlocked("remote_manifest_not_trusted")
            verify_manifest(loaded_manifest, loaded_archive, original, loaded_images)
            check("offhost_roundtrip_db_image_integrity", True)

            postgres(restore, password, "pg_restore", "-U", PASSWORD_USER,
                     "-d", PASSWORD_USER, "--no-owner", "--no-acl",
                     "--exit-on-error", data=loaded_archive,
                     phase="owned_pg_restore")
            old_rows = read_json(restore, password, GET_ROWS)
            check("separate_restore_matches_backup_rows", old_rows == original)
            verify_manifest(loaded_manifest, loaded_archive, old_rows, loaded_images)
            verify_safety_record(signed, key_bytes, SAFETY_SEQUENCE)
            psql(restore, password, reconcile_sql(events),
                 phase="owned_recovery_reconcile")
            after_rows = read_json(restore, password, GET_ROWS)
            owners = read_json(restore, password, GET_OWNERS)
            blocks = read_json(restore, password, GET_BLOCKS)
            candidate = build_public_candidate(
                after_rows, owners, blocks, BACKUP_GENERATION, signed, key_bytes,
                required_safety_sequence=SAFETY_SEQUENCE,
                last_public_generation=PREVIOUS_PUBLIC_GENERATION,
                images=loaded_images,
            )
            check("latest_safety_reapplied_after_offhost_restore",
                  after_rows == expected_rows and candidate["works"] == [1]
                  and candidate["images"] == ["img1.bin"]
                  and candidate["generation"] == 105)
            report["roundtrip_restore_seconds"] = round(time.monotonic() - started, 3)
            report["publish_candidate_count"] = len(candidate["works"])

        report["status"] = "PASS" if all(c["pass"] for c in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError,
            json.JSONDecodeError, RecoveryBlocked, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:72]
    finally:
        if remote_created:
            # UUID에서 생성한 고유 경로에 한정한다. 서버 홈/다른 경로를 정리하지 않는다.
            try:
                remote(f"rm -rf -- {remote_dir}; test ! -e {remote_dir}")
                remote_removed = True
            except RuntimeError:
                report["status"] = "FAIL_REMOTE_CLEANUP"
        removed = []
        for kind, name in reversed(resources):
            if docker_state(kind, name) is True:
                try:
                    if kind == "container":
                        command(["docker", "rm", "-f", "-v", name],
                                phase="cleanup_owned_container", timeout=30)
                    else:
                        command(["docker", kind, "rm", name],
                                phase="cleanup_owned_resource", timeout=30)
                except RuntimeError:
                    pass
            removed.append(docker_state(kind, name) is False)
        report["remote_cleanup_confirmed"] = not remote_created or remote_removed
        report["local_cleanup_confirmed"] = all(removed)
        if not report["remote_cleanup_confirmed"] or not all(removed):
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--key", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output, args.host, args.user, args.key)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(item["pass"] for item in result["checks"]),
        "total": len(result["checks"]),
        "remote_cleanup": result["remote_cleanup_confirmed"],
        "local_cleanup": result["local_cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
