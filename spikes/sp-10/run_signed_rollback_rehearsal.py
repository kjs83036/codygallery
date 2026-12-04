"""서명 안전 원장 + HTTP 공개 + 실제 격리 PG17 스키마를 함께 롤백 검증한다.

운영 자원은 사용하지 않는다. PostgreSQL은 --network none의 일회용 컨테이너이며,
서명 키·안전 하한은 프로세스의 합성 값이다. 원격 CDN/백업/키 보관 검증은 아니다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from uuid import uuid4

from release_gate import ReleaseBlocked, SyntheticReleaseStore, make_artifact, make_candidate
from run_rehearsal import _mock_ci, _static, local_http, request
from run_schema_migration import DB_IMAGE, DB_NAME, DB_USER, cmd, exists_container, psql, scalar
from signed_release_adapter import SignedReleaseAdapter
from trusted_checkpoint import append, bootstrap


OLD_URL = "https://example.invalid/old"
SAFE_URL = "https://example.invalid/safe"
OLD_COMMIT = "a" * 40
SAFE_COMMIT = "b" * 40
NEW_COMMIT = "c" * 40


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_exists")
    container = "cg-sp10-signed-" + uuid4().hex[:12]
    password = secrets.token_hex(20)
    secret = secrets.token_bytes(32)
    database_identity = uuid4().hex
    created = False
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "isolated synthetic signed ledger, local HTTP, postgres:17-alpine",
        "ci_receipt_provider_verified": False,
        "external_trust_floor_persistent": False,
        "real_postgresql_migration": True,
        "remote_cdn_rollback": False,
        "checks": [],
        "status": "IN_PROGRESS",
    }

    def check(case: str, passed: bool) -> None:
        report["checks"].append({"case": case, "pass": bool(passed)})
        if not passed:
            raise RuntimeError("check_failed:" + case)

    def denied(call, code: str) -> bool:
        try:
            call()
        except ReleaseBlocked as exc:
            return str(exc) == code
        return False

    try:
        cmd(["docker", "image", "inspect", DB_IMAGE])
        if exists_container(container):
            raise RuntimeError("container_name_collision")
        created = True
        cmd([
            "docker", "run", "-d", "--name", container,
            "--network", "none", "--restart", "no",
            "--tmpfs", "/var/lib/postgresql/data:rw,nosuid,nodev",
            "-e", f"POSTGRES_USER={DB_USER}", "-e", f"POSTGRES_DB={DB_NAME}",
            "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE,
        ], timeout=60)
        check("postgres_not_published", cmd([
            "docker", "inspect", "--format", "{{json .HostConfig.PortBindings}}", container,
        ]) == "{}")
        check("postgres_network_none", cmd([
            "docker", "inspect", "--format", "{{.HostConfig.NetworkMode}}", container,
        ]) == "none")
        # pg_isready의 소켓 준비는 최초 사용자/DB 생성 완료를 의미하지 않는다.
        # 실제 인증 SQL이 성공해야만 일회용 스키마를 생성한다.
        for attempt in range(1, 61):
            try:
                if scalar(container, password, "SELECT 1;") == "1":
                    report["postgres_auth_attempts"] = attempt
                    break
            except RuntimeError:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("postgres_auth_not_ready")
        check("postgres_authenticated_query_ready", True)
        psql(container, password, f"""
            CREATE TABLE schema_meta(version integer NOT NULL CHECK (version > 0));
            INSERT INTO schema_meta VALUES(2);
            CREATE TABLE database_identity(id uuid PRIMARY KEY);
            INSERT INTO database_identity VALUES ('{database_identity}');
            CREATE TABLE works(id integer PRIMARY KEY, url_key text NOT NULL);
            INSERT INTO works VALUES(1,'https://example.invalid/safe');
        """)

        def database_state() -> tuple[str, int]:
            raw = scalar(container, password, "SELECT replace(id::text, '-', '') || ':' || version FROM database_identity CROSS JOIN schema_meta;")
            identity, version = raw.split(":")
            return identity, int(version)

        def schema_version() -> int:
            return database_state()[1]

        with tempfile.TemporaryDirectory(prefix="cg-sp10-signed-") as temporary:
            root = Path(temporary)
            ledger, anchor = root / "ledger", root / "anchor"
            ledger.mkdir()
            anchor.mkdir()
            bootstrap(
                ledger, anchor, secret,
                [{"kind": "hide_work", "work_id": 999}],
                sequence=10, last_public_generation=10,
            )
            store = SyntheticReleaseStore(root / "release-store")
            service = SignedReleaseAdapter(
                store, ledger=ledger, anchor=anchor, secret=secret,
                minimum_sequence=10, minimum_public_generation=10,
                expected_database_identity=database_identity,
                database_state=database_state,
            )

            def candidate(name: str, url: str, commit: str, safety: int,
                          schema_min: int, schema_max: int, run_id: str):
                files = make_artifact([{"name": name, "url": url}])
                manifest = make_candidate(
                    files, commit=commit, safety_sequence=safety,
                    schema_min=schema_min, schema_max=schema_max,
                )
                receipt = _mock_ci(commit, manifest["artifact_sha256"], run_id=run_id)
                return files, manifest, receipt

            old = candidate("이전 작품", OLD_URL, OLD_COMMIT, 10, 2, 2, "mock-old")
            with local_http(_static(old[0])) as stage:
                status, body, _ = request(stage, "/")
                check("old_candidate_http_smoke", status == 200 and body == old[0]["index.html"])
            service.promote(*old, trusted_commit=OLD_COMMIT, smoke_ok=True)

            with local_http(service.route) as base:
                status, body, _ = request(base, "/catalog.json")
                check("initial_signed_release_http_200", status == 200 and
                      json.loads(body)[0]["url"] == OLD_URL)
                status, _, _ = request(base, "/releases/old/index.html")
                check("direct_snapshot_path_denied", status == 404)

                # 동일 스키마의 다른 DB 신원을 모의하고 공개 및 활성화 차단을 확인한다.
                psql(container, password, f"UPDATE database_identity SET id='{uuid4().hex}';")
                check("wrong_database_identity_closes_http", request(base, "/")[0] == 503)
                check("wrong_database_identity_denies_promotion", denied(
                    lambda: service.promote(*old, trusted_commit=OLD_COMMIT, smoke_ok=True),
                    "database_identity_mismatch"))
                check("wrong_database_preserves_pointer", store.active() == old[1])
                psql(container, password, f"UPDATE database_identity SET id='{database_identity}';")
                check("verified_database_identity_restores_http", request(base, "/")[0] == 200)

                old_anchor = (anchor / "head.json").read_bytes()
                append(
                    ledger, anchor, secret, sequence=11, last_public_generation=11,
                    events=[{"kind": "block_url", "url_digest": sha256(OLD_URL.encode()).hexdigest()}],
                    minimum_sequence=10, minimum_public_generation=10,
                )
                service.minimum_sequence = 11
                service.minimum_public_generation = 11
                new_anchor = (anchor / "head.json").read_bytes()
                new_entry = (ledger / "safety-000000000011.json").read_bytes()
                status, _, _ = request(base, "/")
                check("new_signed_block_closes_old_active_http", status == 503)
                check("outdated_safety_manifest_denied", denied(
                    lambda: service.promote(*old, trusted_commit=OLD_COMMIT, smoke_ok=True),
                    "blocked_url_reexposed"))
                unsafe = candidate("재노출 후보", OLD_URL, OLD_COMMIT, 11, 2, 3, "mock-unsafe")
                check("retested_old_link_denied_by_signed_hash", denied(
                    lambda: service.promote(*unsafe, trusted_commit=OLD_COMMIT, smoke_ok=True),
                    "blocked_url_reexposed"))

                safe_v2 = candidate("안전 후보", SAFE_URL, SAFE_COMMIT, 11, 2, 2, "mock-safe-v2")
                with local_http(_static(safe_v2[0])) as stage:
                    status, body, _ = request(stage, "/catalog.json")
                    check("safe_v2_candidate_http_smoke", status == 200 and body == safe_v2[0]["catalog.json"])
                service.promote(*safe_v2, trusted_commit=SAFE_COMMIT, smoke_ok=True)
                status, body, _ = request(base, "/catalog.json")
                check("signed_safe_v2_restores_http_200", status == 200 and
                      json.loads(body)[0]["url"] == SAFE_URL)

                psql(container, password, """
                    BEGIN;
                    ALTER TABLE works ADD COLUMN status text NOT NULL DEFAULT 'visible';
                    UPDATE schema_meta SET version=3;
                    COMMIT;
                """)
                check("postgres_migrated_to_v3", schema_version() == 3)
                status, _, _ = request(base, "/")
                check("schema_upgrade_closes_v2_http", status == 503)
                check("v2_code_rollback_denied_on_v3_schema", denied(
                    lambda: service.promote(*safe_v2, trusted_commit=SAFE_COMMIT, smoke_ok=True),
                    "schema_incompatible"))

                safe_v3 = candidate("안전 후보 V3", SAFE_URL, NEW_COMMIT, 11, 3, 3, "mock-safe-v3")
                service.promote(*safe_v3, trusted_commit=NEW_COMMIT, smoke_ok=True)
                status, body, _ = request(base, "/")
                check("signed_safe_v3_restores_http_200", status == 200 and body == safe_v3[0]["index.html"])
                check("failed_v2_rollback_preserves_v3_pointer", store.active() == safe_v3[1])

                (anchor / "head.json").write_bytes(old_anchor)
                (ledger / "safety-000000000011.json").unlink()
                status, _, _ = request(base, "/catalog.json")
                check("replayed_old_signed_checkpoint_fails_closed", status == 503)
                (ledger / "safety-000000000011.json").write_bytes(new_entry)
                (anchor / "head.json").write_bytes(new_anchor)
                status, _, _ = request(base, "/")
                check("restored_valid_chain_reopens_http", status == 200)

                (anchor / "head.json").write_bytes(new_anchor.replace(b"11", b"12", 1))
                status, _, _ = request(base, "/")
                check("tampered_checkpoint_fails_closed", status == 503)
                (anchor / "head.json").write_bytes(new_anchor)
                status, _, _ = request(base, "/")
                check("repaired_checkpoint_restores_http", status == 200)

                psql(container, password, """
                    BEGIN;
                    ALTER TABLE works DROP COLUMN status;
                    UPDATE schema_meta SET version=2;
                    COMMIT;
                """)
                check("postgres_rolled_back_to_v2", schema_version() == 2)
                status, _, _ = request(base, "/")
                check("schema_downgrade_closes_v3_http", status == 503)
                # 안전 기록의 최신 세대를 유지한 이전 호환 코드만 재활성화한다.
                service.promote(*safe_v2, trusted_commit=SAFE_COMMIT, smoke_ok=True)
                status, body, _ = request(base, "/catalog.json")
                check("compatible_code_rollback_http_200", status == 200 and
                      body == safe_v2[0]["catalog.json"])
                check("unsafe_old_release_still_denied_after_rollback", denied(
                    lambda: service.promote(*unsafe, trusted_commit=OLD_COMMIT, smoke_ok=True),
                    "blocked_url_reexposed"))
                check("final_pointer_safe", store.active() == safe_v2[1])

        report["temporary_fixture_cleanup"] = not root.exists()
        check("temporary_fixture_cleaned", report["temporary_fixture_cleanup"])
        report["status"] = "PASS"
    except Exception as exc:
        report["status"] = "FAIL"
        report["failure_type"] = type(exc).__name__
        report["failure_code"] = (
            str(exc).splitlines()[0][:120]
            if str(exc).startswith(("check_failed:", "process_failed:", "postgres_"))
            else type(exc).__name__
        )
    finally:
        cleanup = True
        if created:
            subprocess.run(["docker", "rm", "-f", "-v", container],
                           capture_output=True, timeout=30)
            cleanup = not exists_container(container)
        report["container_cleanup_confirmed"] = cleanup
        if not cleanup:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps({
        "status": result["status"],
        "passed": sum(case["pass"] for case in result["checks"]),
        "total": len(result["checks"]),
        "cleanup": result["container_cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
