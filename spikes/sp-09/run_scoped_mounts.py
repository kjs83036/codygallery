"""SP-09 합성 역할별 Docker 마운트 격리 확인 (실제 외부 ACL 아님).

Docker Desktop의 일회용 네트워크 없는 비특권 컨테이너에서 백업
암호문과 래핑 DEK를 별도 읽기 전용 마운트로 전달한다. 운영 키·서버나
외부 스토리지를 사용하지 않으며 생성한 임시 파일은 즉시 폐기한다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
from uuid import uuid4

from key_recovery import wrap_data_key
from safety_manifest import create_manifest, sha256
from sealed_backup import seal


IMAGE = "postgres:17-alpine"


def _docker(args: list[str]) -> bool:
    try:
        result = subprocess.run(
            args, capture_output=True, timeout=45, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    suffix = uuid4().hex[:12]
    owned_names: list[str] = []
    report = {
        "status": "IN_PROGRESS",
        "scope": "disposable local Docker role mount restrictions; synthetic bytes",
        "tests": [],
        "actual_independent_offhost_storage": False,
        "actual_acl_different_os_users": False,
        "actual_kms_key_custody": False,
        "role_mounts_read_only": True,
        "host_network_used": False,
    }

    def check(case: str, success: bool) -> None:
        report["tests"].append({"case": case, "pass": bool(success)})

    try:
        if not _docker(["docker", "image", "inspect", IMAGE]):
            raise RuntimeError("local_image_unavailable")

        with tempfile.TemporaryDirectory(prefix="cg-sp09-scopes-") as td:
            root = Path(td)
            backup_store = root / "encrypted-only"
            recovery_store = root / "wrapped-key-only"
            backup_store.mkdir()
            recovery_store.mkdir()
            data_key, recovery_key = secrets.token_bytes(32), secrets.token_bytes(32)
            dump = b"owned-database-synthetic-archive"
            image = b"owned-synthetic-image"
            rows = [{
                "id": 1, "owner_id": 1, "state": "visible",
                "image": "img1.bin", "image_sha256": sha256(image),
                "url_digest": sha256(b"https://synthetic.invalid/item"),
            }]
            manifest = create_manifest(dump, rows, {"img1.bin": image}, 1)
            blob = seal(manifest, dump, rows, {"img1.bin": image},
                        key_id="role-data-v1", key=data_key)
            recovery_doc = wrap_data_key(
                data_key, data_key_id="role-data-v1",
                backup_sha256=sha256(blob), recovery_key=recovery_key,
                recovery_key_id="role-recovery-v1",
            )
            archive = backup_store / "backup.aead"
            wrapped = recovery_store / "wrapped.json"
            archive.write_bytes(blob)
            wrapped.write_bytes(recovery_doc)
            before_hashes = (sha256(archive.read_bytes()), sha256(wrapped.read_bytes()))

            def probe(name: str, mounts: list[tuple[Path, str]],
                      script: str) -> bool:
                container_name = "cg-sp09-scope-" + name + "-" + suffix
                owned_names.append(container_name)
                arguments = [
                    "docker", "run", "--rm",
                    "--name", container_name,
                    "--network", "none", "--read-only",
                    "--user", "10001:10001", "--cap-drop", "ALL",
                    "--security-opt", "no-new-privileges",
                ]
                for host, destination in mounts:
                    arguments.extend([
                        "--mount",
                        f"type=bind,source={host.resolve()},target={destination},readonly",
                    ])
                arguments.extend([IMAGE, "sh", "-ec", script])
                return _docker(arguments)

            check("backup_role_sees_only_backup", probe(
                "backup", [(backup_store, "/backup")],
                "test -s /backup/backup.aead; test ! -e /recovery/wrapped.json"))
            check("recovery_doc_role_sees_only_wrapped_key", probe(
                "vault", [(recovery_store, "/recovery")],
                "test -s /recovery/wrapped.json; test ! -e /backup/backup.aead"))
            check("restore_role_can_read_both", probe(
                "restore", [(backup_store, "/backup"), (recovery_store, "/recovery")],
                "test -s /backup/backup.aead; test -s /recovery/wrapped.json"))
            check("backup_reader_cannot_overwrite_ciphertext", probe(
                "backup-deny", [(backup_store, "/backup")],
                "if (echo x >> /backup/backup.aead) 2>/dev/null; then exit 17; fi"))
            check("restore_role_cannot_overwrite_wrapped_key", probe(
                "vault-deny", [(backup_store, "/backup"), (recovery_store, "/recovery")],
                "if (echo x >> /recovery/wrapped.json) 2>/dev/null; then exit 18; fi"))
            check("both_files_unchanged_after_denied_writes",
                  (sha256(archive.read_bytes()), sha256(wrapped.read_bytes()))
                  == before_hashes)
            check("recovery_key_not_persisted_as_file",
                  sorted(p.name for p in backup_store.iterdir()) == ["backup.aead"]
                  and sorted(p.name for p in recovery_store.iterdir())
                  == ["wrapped.json"])
        check("temporary_synthetic_folders_purged", not Path(td).exists())
        report["status"] = (
            "PASS" if all(row["pass"] for row in report["tests"]) else "FAIL"
        )
    except (OSError, RuntimeError, ValueError) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc)[:72]
    finally:
        # 타임아웃 시에도 무작위 이름으로 만든 실험 컨테이너만 대상으로 한다.
        cleaned = []
        for name in owned_names:
            try:
                check_state = subprocess.run(
                    ["docker", "container", "inspect", name],
                    capture_output=True, timeout=10, check=False,
                )
                if check_state.returncode == 0:
                    subprocess.run(["docker", "rm", "-f", name],
                                   capture_output=True, timeout=25, check=False)
                verified = subprocess.run(
                    ["docker", "container", "inspect", name],
                    capture_output=True, timeout=10, check=False,
                )
                cleaned.append(verified.returncode != 0)
            except (OSError, subprocess.TimeoutExpired):
                cleaned.append(False)
        report["owned_container_cleanup_confirmed"] = all(cleaned)
        if not report["owned_container_cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(test["pass"] for test in result["tests"]),
        "total": len(result["tests"]),
    }))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
