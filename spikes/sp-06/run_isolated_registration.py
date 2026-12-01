"""SP-06: 격리된 PG17의 URL 동일성·중복 등록·정규화 마이그레이션 검증."""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sp-02"))
from normalize_url import normalize_url
from run_local_atomicity import DB_IMAGE, cmd, docker_resource_state, psql, scalar


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output_already_exists")
    suffix = uuid4().hex[:12]
    network = "cg-sp06-net-" + suffix
    container = "cg-sp06-db-" + suffix
    volume = "cg-sp06-data-" + suffix
    password = secrets.token_hex(20)
    created: list[tuple[str, str]] = []
    checks: list[dict] = []
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": "isolated PG17 Docker --internal; no host ports; synthetic URLs only",
        "checks": checks,
        "status": "IN_PROGRESS",
    }

    def check(case: str, passed: bool, detail: str = "") -> None:
        checks.append({"case": case, "pass": bool(passed), "detail": detail})

    def execute(sql: str, *, error: bool = False) -> str:
        return psql(container, password, sql, expect_error=error)

    def count(sql: str) -> int:
        return scalar(container, password, sql)

    try:
        cmd(["docker", "image", "inspect", DB_IMAGE])
        for kind, name in (("network", network), ("volume", volume), ("container", container)):
            if docker_resource_state(kind, name) is not False:
                raise RuntimeError("preexisting_or_unknown_docker_resource")
        created.append(("network", network))
        cmd(["docker", "network", "create", "--internal", network])
        created.append(("volume", volume))
        cmd(["docker", "volume", "create", "--label", "codygallery.spike=sp06", volume])
        created.append(("container", container))
        cmd(["docker", "run", "-d", "--name", container, "--network", network,
             "--restart", "no", "--mount",
             f"type=volume,source={volume},target=/var/lib/postgresql/data",
             "-e", "POSTGRES_USER=cg_spike", "-e", "POSTGRES_DB=cg_spike",
             "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE])
        for _ in range(60):
            ready = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-U", "cg_spike", "-d", "cg_spike"],
                capture_output=True, timeout=10,
            )
            if ready.returncode == 0:
                try:
                    if execute("SELECT 1;") == "1":
                        break
                except RuntimeError:
                    pass
            time.sleep(0.3)
        else:
            raise RuntimeError("postgres_not_ready")

        execute("""
            CREATE TABLE works (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                identity_key text NOT NULL UNIQUE,
                navigation_url text NOT NULL,
                owner text NOT NULL,
                visibility text NOT NULL DEFAULT 'public'
                    CHECK (visibility IN ('public', 'hidden')),
                version integer NOT NULL DEFAULT 1
            );
            CREATE TABLE blocked_keys (identity_key text PRIMARY KEY);
            CREATE FUNCTION reject_blocked() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF EXISTS (SELECT 1 FROM blocked_keys WHERE identity_key = NEW.identity_key) THEN
                    RAISE EXCEPTION 'blocked_url';
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER works_blocked BEFORE INSERT OR UPDATE OF identity_key
                ON works FOR EACH ROW EXECUTE FUNCTION reject_blocked();
            CREATE TABLE legacy_urls (raw_url text PRIMARY KEY);
        """)

        raw = "https://Example.invalid/start"
        key = normalize_url(raw).identity_key
        create_sql = (
            "INSERT INTO works(identity_key,navigation_url,owner) "
            f"VALUES ({quote(key)},{quote(raw)},'student-a') "
            "ON CONFLICT (identity_key) DO NOTHING;"
        )
        with ThreadPoolExecutor(max_workers=10) as pool:
            list(pool.map(lambda _: execute(create_sql), range(20)))
        check("06E_20_concurrent_same_key_one_row",
              count("SELECT count(*) FROM works;") == 1)

        alternate = normalize_url("https://example.invalid:443/start").identity_key
        check("06E_default_port_same_identity_key", alternate == key)
        execute("UPDATE works SET visibility='hidden' WHERE id=1;")
        execute(create_sql)
        check("06E_hidden_row_still_unique",
              count("SELECT count(*) FROM works;") == 1
              and count("SELECT count(*) FROM works WHERE visibility='hidden';") == 1)

        blocked = normalize_url("https://example.invalid/blocked").identity_key
        execute(f"INSERT INTO blocked_keys(identity_key) VALUES ({quote(blocked)});")
        execute(
            "INSERT INTO works(identity_key,navigation_url,owner) "
            f"VALUES ({quote(blocked)},{quote(blocked)},'student-a');",
            error=True,
        )
        check("06E_blocked_insert_rejected",
              count("SELECT count(*) FROM works;") == 1)
        execute(
            f"UPDATE works SET identity_key={quote(blocked)} WHERE id=1;",
            error=True,
        )
        check("06E_blocked_update_atomic",
              count(f"SELECT count(*) FROM works WHERE identity_key={quote(key)};") == 1)

        # 소유자의 단순 표기 수정은 비교키와 버전을 유지한다.
        alternate_raw = "https://example.invalid:443/start"
        execute(
            f"UPDATE works SET navigation_url={quote(alternate_raw)}"
            f" WHERE id=1 AND identity_key={quote(key)} AND owner='student-a';"
        )
        check("06E_display_only_update_keeps_version",
              count("SELECT count(*) FROM works WHERE id=1 AND version=1;") == 1)

        target = normalize_url("https://example.invalid/other").identity_key
        execute(
            "INSERT INTO works(identity_key,navigation_url,owner) "
            f"VALUES ({quote(target)},{quote(target)},'student-b');"
        )
        execute(f"UPDATE works SET identity_key={quote(target)} WHERE id=1;", error=True)
        check("06E_conflict_update_preserves_original",
              count(f"SELECT count(*) FROM works WHERE identity_key={quote(key)};") == 1
              and count(f"SELECT count(*) FROM works WHERE identity_key={quote(target)};") == 1)

        changed = normalize_url("https://example.invalid/new-path").identity_key
        execute(
            "UPDATE works SET identity_key=" + quote(changed)
            + ", navigation_url=" + quote(changed)
            + ", version=version+1 WHERE id=1 AND owner='student-a' AND version=1;"
        )
        check("06E_real_url_update_increments_version",
              count(f"SELECT count(*) FROM works WHERE id=1 AND version=2 "
                    f"AND identity_key={quote(changed)};") == 1)

        update_sql = "UPDATE works SET version=version+1 WHERE id=1 AND version=2;"
        with ThreadPoolExecutor(max_workers=10) as pool:
            list(pool.map(lambda _: execute(update_sql), range(20)))
        check("06E_20_concurrent_version_cas_one_winner",
              count("SELECT count(*) FROM works WHERE id=1 AND version=3;") == 1)

        # 구버전 정규화 규칙 때문에 중복키가 서로 다른 데이터로 들어온 상황을 재현한다.
        legacy = [
            "https://Example.invalid",
            "https://example.invalid:443/",
            "https://example.invalid/a",
            "https://example.invalid/A",
        ]
        for url in legacy:
            execute(f"INSERT INTO legacy_urls(raw_url) VALUES ({quote(url)});")
        before = count("SELECT count(*) FROM legacy_urls;")
        groups: dict[str, list[str]] = defaultdict(list)
        for item in execute("SELECT raw_url FROM legacy_urls ORDER BY raw_url;").splitlines():
            groups[normalize_url(item).identity_key].append(item)
        collisions = {key: urls for key, urls in groups.items() if len(urls) > 1}
        report["migration_collisions"] = collisions
        check("06F_collision_inventory_one_group_two_rows",
              len(collisions) == 1 and len(next(iter(collisions.values()))) == 2)
        check("06F_no_implicit_merge_or_delete",
              count("SELECT count(*) FROM legacy_urls;") == before == 4)
        check("06F_case_sensitive_paths_preserved",
              normalize_url(legacy[2]).identity_key != normalize_url(legacy[3]).identity_key)

        # 서로 다른 원문 표기를 각 요청에서 정규화한 뒤 DB 유일성으로 연결한다.
        variants = ["https://Example.invalid:443/concurrent", "HTTPS://example.invalid/concurrent",
                    "https://EXAMPLE.invalid/concurrent", "https://example.invalid:443/concurrent"]
        def register_variant(raw_url: str) -> str:
            candidate = normalize_url(raw_url)
            return execute("INSERT INTO works(identity_key,navigation_url,owner) VALUES ("
                           + quote(candidate.identity_key) + "," + quote(candidate.navigation_url)
                           + ",'student-variant') ON CONFLICT (identity_key) DO NOTHING RETURNING id;")
        with ThreadPoolExecutor(max_workers=10) as pool:
            inserted = list(pool.map(register_variant, variants * 5))
        variant_key = normalize_url(variants[0]).identity_key
        check("06E_20_mixed_normalized_variants_one_insert",
              sum(bool(value) for value in inserted) == 1 and
              count(f"SELECT count(*) FROM works WHERE identity_key={quote(variant_key)};") == 1)
        stored = execute(f"SELECT navigation_url FROM works WHERE identity_key={quote(variant_key)};")
        check("06E_mixed_variant_original_preserved", stored in variants)

        distinct = ["https://example.invalid/distinct?x=1&y=2",
                    "https://example.invalid/distinct?y=2&x=1",
                    "https://example.invalid/distinct#one", "https://example.invalid/distinct#two",
                    "http://example.invalid/distinct", "https://example.invalid/distinct"]
        with ThreadPoolExecutor(max_workers=6) as pool:
            inserted = list(pool.map(register_variant, distinct))
        check("06E_conservative_distinct_variants_not_collapsed", all(inserted) and
              len(set(normalize_url(url).identity_key for url in distinct)) == len(distinct))
        report["status"] = "PASS" if all(item["pass"] for item in checks) else "FAIL"
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = type(exc).__name__ + ":" + str(exc).splitlines()[0][:80]
    finally:
        cleanup = []
        for kind, name in reversed(created):
            if docker_resource_state(kind, name) is True:
                if kind == "container":
                    subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)
                else:
                    subprocess.run(["docker", kind, "rm", name], capture_output=True)
            cleanup.append(docker_resource_state(kind, name) is False)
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
    print(json.dumps({
        "status": result["status"], "passed": sum(bool(x["pass"]) for x in result["checks"]),
        "total": len(result["checks"]), "cleanup_confirmed": result["cleanup_confirmed"],
        "failure_code": result.get("failure_code"),
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
