"""SP-02/03/04 통합 합성 실험: 격리 PG17 outbox를 로컬 HTTP 발행과 연결한다.

작업 소비·발행은 단일 코디네이터 프로세스에서 직렬화한다. 다중 노드 발행의
원자적 CAS와 안전 기록의 독립 복구는 실제 운영 게이트에서 별도로 검증한다.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Thread
import time
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sp-02"), str(ROOT / "sp-03"), str(ROOT / "sp-04")]
from run_local_atomicity import DB_IMAGE, cmd, docker_resource_state, psql, scalar
from publisher import SyntheticPublisher
from safety_gate import SafeGallery, SafetyLedger, make_http_server


URL_A = "https://example.invalid/a"
URL_B = "https://example.invalid/b"
URL_C = "https://example.invalid/c"


def one(name: str, url: str) -> list[dict]:
    return [{"name": name, "url": url}]


def sql_json(value: object) -> str:
    """이 합성 실험에서 사용하는 자체 생성 값만 SQL 리터럴로 직렬화한다."""
    return "'" + json.dumps(value, ensure_ascii=True, separators=(",", ":")).replace("'", "''") + "'::jsonb"


class Queue:
    def __init__(self, container: str, password: str):
        self.container = container
        self.password = password

    def execute(self, statement: str) -> str:
        return psql(self.container, self.password, statement)

    def count(self, where: str = "TRUE") -> int:
        return scalar(self.container, self.password, f"SELECT count(*) FROM outbox WHERE {where};")

    def enqueue(self, version: int, cards: list[dict], *, rollback: bool = False) -> None:
        statement = f"""
            BEGIN;
            WITH changed AS (
              INSERT INTO works(id,version,cards) VALUES (1,{version},{sql_json(cards)})
                ON CONFLICT(id) DO UPDATE SET version=EXCLUDED.version,cards=EXCLUDED.cards
                WHERE works.version < EXCLUDED.version
              RETURNING id,version,cards
            )
            INSERT INTO outbox(work_id,version,payload)
              SELECT id,version,cards FROM changed;
            {"ROLLBACK" if rollback else "COMMIT"};
        """
        self.execute(statement)

    def version(self) -> int:
        return scalar(self.container, self.password, "SELECT version FROM works WHERE id=1;")

    def claim(self, now: int, *, lease: int = 10) -> dict | None:
        token = secrets.token_hex(16)
        sql = f"""
            WITH candidate AS (
              SELECT id FROM outbox
               WHERE (status='pending' AND available_at<={now})
                  OR (status='running' AND lease_until<={now})
               ORDER BY version DESC,id
               FOR UPDATE SKIP LOCKED LIMIT 1
            ), acquired AS (
              UPDATE outbox AS o SET status='running',token='{token}',
                lease_until={now + lease},attempts=attempts+1
              FROM candidate WHERE o.id=candidate.id
              RETURNING o.id,o.version,o.payload,o.token,o.lease_until,o.attempts
            )
            SELECT row_to_json(acquired)::text FROM acquired;
        """
        raw = self.execute(sql)
        return json.loads(raw) if raw else None

    def is_current_claim(self, job: dict, now: int) -> bool:
        return scalar(self.container, self.password, f"""
            SELECT count(*) FROM outbox
            WHERE id={job['id']} AND status='running'
              AND token='{job['token']}' AND lease_until>{now};
        """) == 1

    def ack(self, job: dict, now: int, *, status: str = "done") -> bool:
        if status not in {"done", "superseded"}:
            raise ValueError("invalid ack status")
        raw = self.execute(f"""
            UPDATE outbox SET status='{status}',token=NULL,lease_until=NULL
            WHERE id={job['id']} AND status='running' AND token='{job['token']}'
              AND lease_until>{now} RETURNING id;
        """)
        return raw == str(job["id"])

    def retry(self, job: dict, now: int, *, backoff: int = 5) -> bool:
        raw = self.execute(f"""
            UPDATE outbox SET status='pending',token=NULL,lease_until=NULL,
              available_at={now + backoff}
            WHERE id={job['id']} AND status='running' AND token='{job['token']}'
              AND lease_until>{now} RETURNING id;
        """)
        return raw == str(job["id"])

    def states(self) -> list[dict]:
        raw = self.execute("SELECT row_to_json(q)::text FROM (SELECT version,status,attempts FROM outbox ORDER BY version) q;")
        return [json.loads(line) for line in raw.splitlines() if line]


def consume(queue: Queue, publisher: SyntheticPublisher, job: dict, now: int, public_url: str,
            *, fail_before_activate: bool = False, fail_before_ack: bool = False) -> str:
    # 단일 코디네이터에서 출고를 직렬 처리하는 실험. 프로세스 간 fencing과는 구분한다.
    if not queue.is_current_claim(job, now):
        return "rejected_stale_token"
    current_version = queue.version()
    if job["version"] < current_version:
        if not queue.ack(job, now, status="superseded"):
            raise RuntimeError("superseded_ack_rejected")
        return "superseded"
    if job["version"] > current_version:
        raise RuntimeError("outbox_ahead_of_database")
    try:
        published = publisher.publish(job["version"], job["payload"],
                                      fail_before_activate=fail_before_activate)
    except (RuntimeError, ValueError, OSError):
        if not queue.retry(job, now, backoff=5):
            raise RuntimeError("retry_transition_rejected") from None
        return "retry_scheduled"
    manifest = publisher.active()
    if manifest is None or manifest["version"] < job["version"]:
        raise RuntimeError("publication_not_verified")
    if not public_matches(public_url, job):
        if not queue.retry(job, now, backoff=5):
            raise RuntimeError("public_verification_retry_rejected")
        return "public_verification_retry"
    if fail_before_ack:
        return "crash_after_publication"
    if not queue.ack(job, now):
        raise RuntimeError("publication_ack_rejected")
    return "published" if published else "already_published"


def http_read(base: str, path: str = "/") -> tuple[int, bytes]:
    try:
        with urlopen(base + path, timeout=3) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def public_matches(base: str, job: dict) -> bool:
    try:
        html_status, _ = http_read(base)
        catalog_status, catalog = http_read(base, "/catalog.json")
        return (html_status == 200 and catalog_status == 200
                and json.loads(catalog) == job["payload"])
    except (OSError, ValueError):
        return False


def case(report: dict, name: str, passed: bool, **details: object) -> None:
    report["checks"].append({"case": name, "pass": passed, **details})
    if not passed:
        raise RuntimeError("assertion_failed_" + name)


def process_consume(queue: Queue, root: Path, base: str, now: int, *, crash: bool = False):
    """별도 실행기 프로세스에서 claim부터 실행한다. 합성 암호는 표준 입력으로만 전달한다."""
    script = """
import json, os, sys
from pathlib import Path
from outbox_rehearsal import Queue, SyntheticPublisher, consume
args = json.load(sys.stdin)
q = Queue(args['container'], args['password'])
job = q.claim(args['now'])
if job is None:
    print('no_claim')
    raise SystemExit(0)
result = consume(q, SyntheticPublisher(Path(args['root'])), job, args['now'], args['base'],
                 fail_before_ack=args['crash'])
if args['crash'] and result == 'crash_after_publication':
    os._exit(73)
print(result)
"""
    return subprocess.run([sys.executable, "-O", "-c", script], cwd=Path(__file__).resolve().parent,
                          input=json.dumps({"container": queue.container, "password": queue.password,
                                            "root": str(root), "base": base, "now": now, "crash": crash}),
                          text=True, encoding="utf-8", capture_output=True, timeout=40)


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("output already exists")
    nonce = uuid4().hex[:12]
    network = "cg-outbox-net-" + nonce
    container = "cg-outbox-db-" + nonce
    volume = "cg-outbox-data-" + nonce
    password = secrets.token_hex(20)
    created: list[tuple[str, str]] = []
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(),
              "environment": "Windows Docker Desktop, disposable PG17 --internal, loopback HTTP",
              "checks": [], "status": "IN_PROGRESS"}
    try:
        cmd(["docker", "image", "inspect", DB_IMAGE])
        for kind, name in (("network", network), ("volume", volume), ("container", container)):
            if docker_resource_state(kind, name) is not False:
                raise RuntimeError("existing_or_unknown_docker_resource")
        created.append(("network", network))
        cmd(["docker", "network", "create", "--internal", network])
        created.append(("volume", volume))
        cmd(["docker", "volume", "create", "--label", "codygallery.spike=outbox", volume])
        created.append(("container", container))
        cmd(["docker", "run", "-d", "--name", container, "--network", network,
             "--restart", "no", "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
             "-e", "POSTGRES_USER=cg_spike", "-e", "POSTGRES_DB=cg_spike",
             "-e", f"POSTGRES_PASSWORD={password}", DB_IMAGE])
        queue = Queue(container, password)
        for _ in range(60):
            ready = subprocess.run(["docker", "exec", container, "pg_isready", "-U", "cg_spike",
                                    "-d", "cg_spike"], capture_output=True, timeout=10)
            if ready.returncode == 0:
                try:
                    if queue.execute("SELECT 1;") == "1":
                        break
                except RuntimeError:
                    pass
            time.sleep(0.3)
        else:
            raise RuntimeError("postgres_not_ready")
        schema = """
          BEGIN;
          CREATE TABLE works(id bigint PRIMARY KEY,version integer NOT NULL,cards jsonb NOT NULL);
          CREATE TABLE outbox(
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            work_id bigint NOT NULL REFERENCES works(id),
            version integer NOT NULL UNIQUE,
            payload jsonb NOT NULL,
            status text NOT NULL DEFAULT 'pending',
            token text, lease_until integer,available_at integer NOT NULL DEFAULT 0,
            attempts integer NOT NULL DEFAULT 0
          );
          COMMIT;
        """
        for attempt in range(20):
            try:
                queue.execute(schema)
                break
            except RuntimeError:
                if attempt == 19:
                    raise RuntimeError("postgres_schema_not_ready") from None
                time.sleep(0.3)
        with tempfile.TemporaryDirectory(prefix="cg-sp03-outbox-") as temp:
            root = Path(temp) / "publication"
            ledger = SafetyLedger(root)
            ledger.initialize()
            publisher = SyntheticPublisher(root)
            with make_http_server(SafeGallery(publisher, ledger)) as server:
                server_thread = Thread(target=server.serve_forever, daemon=True)
                server_thread.start()
                base = f"http://127.0.0.1:{server.server_port}"
                try:
                    case(report, "before_initial_publish_maintenance", http_read(base)[0] == 503)
                    queue.enqueue(1, one("A", URL_A))
                    case(report, "commit_work_and_outbox", queue.version() == 1 and queue.count() == 1)
                    with ThreadPoolExecutor(max_workers=12) as pool:
                        claims = list(pool.map(lambda _: queue.claim(100), range(12)))
                    successes = [claim for claim in claims if claim]
                    case(report, "concurrent_claim_once", len(successes) == 1, claim_count=len(successes))
                    original_claim = successes[0]
                    case(report, "leased_job_unavailable", queue.claim(109) is None)
                    renewed_claim = queue.claim(110)
                    case(report, "expired_lease_reclaim", renewed_claim is not None and
                         renewed_claim["token"] != original_claim["token"])
                    case(report, "stale_claim_fenced", consume(queue, publisher, original_claim, 110, base)
                         == "rejected_stale_token" and not queue.ack(original_claim, 110))
                    outcome = consume(queue, publisher, renewed_claim, 110, base, fail_before_activate=True)
                    case(report, "injected_failure_schedules_retry", outcome == "retry_scheduled" and
                         http_read(base)[0] == 503 and queue.claim(114) is None)
                    retry = queue.claim(115)
                    case(report, "backoff_retry_publishes", retry is not None and
                         consume(queue, publisher, retry, 115, base) == "published" and
                         http_read(base)[0] == 200 and URL_A.encode() in http_read(base)[1])
                    case(report, "no_old_job_after_ack", queue.claim(116) is None and
                         queue.count("status='done'") == 1)

                    # 삭제 대상이 현재 공개된 상태에서 먼저 안전 차단한다.
                    case(report, "emergency_block_disables_old_publication", ledger.block(URL_A) and
                         http_read(base)[0] == 503)
                    # 운영 디스크 쓰기 오류처럼 RuntimeError 외의 발행 실패도 재시도 상태로 전이한다.
                    queue.enqueue(2, one("B", URL_B))
                    transient = queue.claim(120)
                    with patch.object(publisher, "publish", side_effect=OSError("simulated IO")):
                        transient_result = consume(queue, publisher, transient, 120, base)
                    case(report, "io_failure_schedules_retry", transient_result == "retry_scheduled" and
                         queue.claim(124) is None and http_read(base)[0] == 503)
                    resumed = queue.claim(125)
                    case(report, "io_failure_recovery", resumed is not None and
                         consume(queue, publisher, resumed, 125, base) == "published")
                    case(report, "next_version_restores_safe_http", http_read(base)[0] == 200 and
                         URL_A.encode() not in http_read(base)[1])
                    restarted_publisher = SyntheticPublisher(root)
                    restarted_ledger = SafetyLedger(root)
                    restarted_gallery = SafeGallery(restarted_publisher, restarted_ledger)
                    restart_code, restart_body, _ = restarted_gallery.asset("/")
                    case(report, "publisher_and_safety_restart_read_durable_state",
                         restart_code == 200 and URL_A.encode() not in restart_body and
                         restarted_ledger.read()["generation"] == 1 and
                         restarted_publisher.active()["version"] == 2)
                    queue.enqueue(3, one("C", URL_C))
                    queue.enqueue(4, one("B latest", URL_B))
                    freshest = queue.claim(130)
                    case(report, "highest_generation_claimed_first", freshest is not None and
                         freshest["version"] == 4)
                    case(report, "new_generation_published", consume(queue, publisher, freshest, 130, base)
                         == "published" and publisher.active()["version"] == 4)
                    older = queue.claim(131)
                    case(report, "superseded_outbox_not_published", older is not None and
                         older["version"] == 3 and consume(queue, publisher, older, 131, base)
                         == "superseded" and publisher.active()["version"] == 4)
                    case(report, "blocked_url_not_in_catalog", URL_A.encode() not in
                         http_read(base, "/catalog.json")[1])

                    # DB 커밋 이후 공개 성공, ack 직전 크래시로 같은 작업이 재실행된다.
                    queue.enqueue(5, one("B final", URL_B))
                    in_flight = queue.claim(140)
                    case(report, "publication_before_ack_simulated_crash", in_flight is not None and
                         consume(queue, publisher, in_flight, 140, base, fail_before_ack=True)
                         == "crash_after_publication" and queue.count("status='running'") == 1)
                    snapshots_before = len(list((root / "snapshots").iterdir()))
                    case(report, "stale_ack_after_reclaim_rejected", queue.claim(150) is not None and
                         not queue.ack(in_flight, 150))
                    reissued = queue.claim(160)
                    # 앞선 150 시점 claim을 소비하지 않아 lease가 160에 재만료됐다.
                    case(report, "replay_idempotent_and_ack", reissued is not None and
                         consume(queue, SyntheticPublisher(root), reissued, 160, base) == "already_published" and
                         len(list((root / "snapshots").iterdir())) == snapshots_before)
                    case(report, "replayed_ack_has_no_duplicate_job",
                         queue.count("version=5 AND status='done'") == 1 and queue.claim(161) is None)
                    case(report, "old_version_cannot_restore", publisher.publish(3, one("C", URL_C)) is False and
                         publisher.active()["version"] == 5)
                    before = queue.count()
                    queue.enqueue(6, one("rollback", URL_C), rollback=True)
                    case(report, "rolled_back_update_has_no_outbox", queue.version() == 5 and
                         queue.count() == before)
                    queue.enqueue(3, one("stale", URL_C))
                    case(report, "stale_enqueue_cannot_create_ghost_event", queue.version() == 5 and
                         queue.count() == before)
                    queue.enqueue(5, one("duplicate", URL_C))
                    case(report, "duplicate_enqueue_is_idempotent", queue.version() == 5 and
                         queue.count() == before)
                    case(report, "no_pending_jobs_after_recovery", queue.count("status='pending' OR status='running'") == 0)
                    case(report, "final_http_and_db_consistent", http_read(base)[0] == 200 and
                         b"B final" in http_read(base)[1] and queue.version() == publisher.active()["version"])
                    # 실제 별도 소비자의 ACK 직전 비정상 종료와 동시 재실행을 확인한다.
                    queue.enqueue(6, one("process restart", URL_B))
                    crashed = process_consume(queue, root, base, 200, crash=True)
                    case(report, "process_exit_before_ack", crashed.returncode == 73 and
                         queue.count("version=6 AND status='running'") == 1 and
                         publisher.active()["version"] == 6 and b"process restart" in http_read(base)[1],
                         exit_code=crashed.returncode)
                    snapshots_before = len(list((root / "snapshots").iterdir()))
                    early = process_consume(queue, root, base, 209)
                    case(report, "separate_process_before_lease_expiry", early.returncode == 0 and
                         early.stdout.strip() == "no_claim")
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        processes = list(pool.map(lambda _: process_consume(queue, root, base, 210), range(2)))
                    outcomes = sorted(p.stdout.strip() for p in processes)
                    case(report, "two_process_recovery_one_ack", all(p.returncode == 0 for p in processes) and
                         outcomes == ["already_published", "no_claim"] and
                         queue.count("version=6 AND status='done' AND attempts=2") == 1 and
                         len(list((root / "snapshots").iterdir())) == snapshots_before, outcomes=outcomes)
                    case(report, "process_recovery_public_consistent", queue.version() == publisher.active()["version"] == 6
                         and http_read(base)[0] == 200 and b"process restart" in http_read(base)[1])
                    report["final_active_version"] = publisher.active()["version"]
                    report["outbox_states"] = queue.states()
                finally:
                    server.shutdown()
                    server_thread.join(timeout=5)
        report["status"] = "PASS" if all(check["pass"] for check in report["checks"]) else "FAIL"
    except (OSError, RuntimeError, ValueError, AssertionError, subprocess.TimeoutExpired) as exc:
        report["status"] = "FAIL"
        report["failure_code"] = str(exc).splitlines()[0][:100]
    finally:
        for kind, name in reversed(created):
            if docker_resource_state(kind, name) is True:
                operation = ["docker", "rm", "-f", "-v", name] if kind == "container" else ["docker", kind, "rm", name]
                subprocess.run(operation, capture_output=True, timeout=30)
        report["cleanup_confirmed"] = all(docker_resource_state(kind, name) is False
                                          for kind, name in created)
        if not report["cleanup_confirmed"]:
            report["status"] = "FAIL_CLEANUP"
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    result = run(parser.parse_args().output)
    print(json.dumps({"status": result["status"],
                      "checks_passed": sum(c["pass"] for c in result["checks"]),
                      "checks_total": len(result["checks"]),
                      "cleanup_confirmed": result["cleanup_confirmed"],
                      "failure_code": result.get("failure_code")}, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
