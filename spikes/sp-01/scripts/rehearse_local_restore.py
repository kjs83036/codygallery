"""격리 Docker 네트워크에서 합성 PostgreSQL 백업·복원과 Django 복구를 검증한다.

기존 컨테이너/DB에 접근하지 않고 고유 이름의 일회용 자원만 생성·정리한다.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import time
from uuid import uuid4


def command(args: list[str], *, phase: str, data: bytes | None = None,
            timeout: int = 60) -> bytes:
    """민감 인자가 포함될 수 있는 표준 오류/명령어를 출력하지 않는다."""
    try:
        result = subprocess.run(args, input=data, capture_output=True,
                                timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{phase}: {type(exc).__name__}") from None
    if result.returncode != 0:
        raise RuntimeError(f"{phase}: exit {result.returncode}")
    return result.stdout


def pg(container: str, password: str, *args: str,
       data: bytes | None = None, phase: str = "postgres") -> bytes:
    return command(["docker", "exec", "-i", "-e", f"PGPASSWORD={password}",
                    container, *args], data=data, phase=phase)


def await_postgres(container: str, password: str) -> None:
    for _ in range(50):
        try:
            pg(container, password, "pg_isready", "-U", "sp01", "-d", "sp01",
               phase="readiness")
            return
        except RuntimeError:
            time.sleep(0.4)
    raise RuntimeError("postgres readiness: timeout")


def rows(container: str, password: str) -> bytes:
    return pg(container, password, "psql", "-U", "sp01", "-d", "sp01",
              "-X", "-q", "-t", "-A", "-F", "|", "-v", "ON_ERROR_STOP=1",
              "-c", "SELECT id, title FROM public.restore_probe ORDER BY id",
              phase="row verification").strip()


def run_rehearsal(output: Path, app_image: str, db_image: str) -> dict:
    nonce = uuid4().hex[:12]
    network = f"cg-restore-{nonce}"
    source = f"cg-source-{nonce}"
    target = f"cg-target-{nonce}"
    app = f"cg-api-{nonce}"
    source_volume = f"cg-source-data-{nonce}"
    target_volume = f"cg-target-data-{nonce}"
    password = secrets.token_hex(20)  # 합성 DB의 일회용 암호, 로그/증거 저장 금지
    secret_key = secrets.token_hex(40)
    containers: list[str] = []
    volumes: list[str] = []
    created_network = False
    started_at = datetime.now(timezone.utc).isoformat()
    try:
        app_digest = command(["docker", "image", "inspect", app_image,
                              "--format", "{{.Id}}"], phase="app image").decode().strip()
        db_digest = command(["docker", "image", "inspect", db_image,
                             "--format", "{{.Id}}"], phase="db image").decode().strip()
        command(["docker", "network", "create", "--internal", network],
                phase="private network")
        created_network = True
        for name in (source_volume, target_volume):
            command(["docker", "volume", "create", "--label",
                     "codygallery.spike=local-restore", "--label",
                     f"codygallery.run={nonce}", name], phase="isolated volume")
            volumes.append(name)
        for name, volume in ((source, source_volume), (target, target_volume)):
            command(["docker", "run", "-d", "--name", name,
                     "--network", network, "--restart", "no",
                     "--mount", f"type=volume,source={volume},target=/var/lib/postgresql/data",
                     "-e", "POSTGRES_USER=sp01", "-e", "POSTGRES_DB=sp01",
                     "-e", f"POSTGRES_PASSWORD={password}", db_image],
                    phase="start disposable postgres")
            containers.append(name)
            await_postgres(name, password)

        fixture = ("CREATE TABLE public.restore_probe ("
                   "id integer PRIMARY KEY, title text NOT NULL);"
                   "INSERT INTO public.restore_probe VALUES "
                   "(1,'featured'),(2,'student'),(3,'disabled');")
        pg(source, password, "psql", "-U", "sp01", "-d", "sp01", "-X",
           "-v", "ON_ERROR_STOP=1", "-f", "-", data=fixture.encode(),
           phase="create synthetic fixture")
        before = rows(source, password)
        dump = pg(source, password, "pg_dump", "-U", "sp01", "-d", "sp01",
                  "-Fc", "--no-owner", "--no-acl", "-t",
                  "public.restore_probe", phase="backup")
        if not dump:
            raise RuntimeError("backup: empty")
        pg(target, password, "pg_restore", "-U", "sp01", "-d", "sp01",
           "--no-owner", "--no-acl", "--exit-on-error", data=dump,
           phase="restore")
        after = rows(target, password)
        expected = b"1|featured\n2|student\n3|disabled"
        if before != expected or after != before:
            raise RuntimeError("synthetic rows: mismatch")

        # 컨테이너 자체가 사라져도 볼륨에 복원한 데이터가 남는지 확인한다.
        command(["docker", "rm", "-f", target],
                phase="remove target container", timeout=20)
        containers.remove(target)
        command(["docker", "run", "-d", "--name", target,
                 "--network", network, "--restart", "no",
                 "--mount", f"type=volume,source={target_volume},target=/var/lib/postgresql/data",
                 "-e", "POSTGRES_USER=sp01", "-e", "POSTGRES_DB=sp01",
                 "-e", f"POSTGRES_PASSWORD={password}", db_image],
                phase="recreate target container")
        containers.append(target)
        await_postgres(target, password)
        after_recreate = rows(target, password)
        if after_recreate != before:
            raise RuntimeError("volume persistence: mismatch")

        command(["docker", "stop", "--time", "2", source],
                phase="stop source", timeout=15)
        db_url = f"postgresql://sp01:{password}@{target}:5432/sp01?sslmode=disable"
        command(["docker", "run", "-d", "--name", app, "--network", network,
                 "--restart", "no", "--read-only", "--tmpfs", "/tmp",
                 "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                 "-e", "SP01_ENV=cloud", "-e", f"DJANGO_SECRET_KEY={secret_key}",
                 "-e", "ALLOWED_HOSTS=127.0.0.1,localhost",
                 "-e", f"DATABASE_URL={db_url}", app_image], phase="start restored API")
        containers.append(app)

        probe_script = (
            "import json,time,urllib.request\n"
            "checks={}\n"
            "for path in ('/healthz/','/probe/','/readyz/'):\n"
            " r=urllib.request.urlopen('http://127.0.0.1:8000'+path,timeout=5)\n"
            " body=r.read()\n"
            " assert r.status==200 and r.headers.get('X-Spike')=='codygallery-sp01'\n"
            " if path=='/readyz/': assert b'ready' in body\n"
            " checks[path]=r.status\n"
            "print(json.dumps(checks))\n")
        responses = None
        for _ in range(30):
            try:
                raw = command(["docker", "exec", app, "python", "-c", probe_script],
                              phase="loopback API", timeout=12)
                responses = json.loads(raw.decode())
                break
            except RuntimeError:
                time.sleep(0.5)
        if responses is None:
            raise RuntimeError("loopback API: timeout")
        result = {
            "status": "PASS", "started_at_utc": started_at,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "environment": "local Docker, isolated --internal network, no published ports",
            "source_database": "new synthetic PostgreSQL 17 container",
            "target_database": "new synthetic PostgreSQL 17 container",
            "source_stopped_before_api_check": True,
            "row_count": 3, "source_sha256": hashlib.sha256(before).hexdigest(),
            "restored_sha256": hashlib.sha256(after).hexdigest(),
            "target_container_recreated": True,
            "after_recreate_sha256": hashlib.sha256(after_recreate).hexdigest(),
            "named_volumes_removed_after_test": True,
            "backup_bytes": len(dump), "api_status": responses,
            "app_image": app_image, "app_image_id": app_digest,
            "db_image": db_image, "db_image_id": db_digest,
            "original_neon_or_aws_modified": False,
        }
    finally:
        cleanup_failed = False
        for name in reversed(containers):
            removed = subprocess.run(["docker", "rm", "-f", "-v", name],
                                     capture_output=True, timeout=20, check=False)
            cleanup_failed |= removed.returncode != 0
        for name in reversed(volumes):
            removed = subprocess.run(["docker", "volume", "rm", name],
                                     capture_output=True, timeout=20, check=False)
            cleanup_failed |= removed.returncode != 0
        if created_network:
            removed = subprocess.run(["docker", "network", "rm", network],
                                     capture_output=True, timeout=20, check=False)
            cleanup_failed |= removed.returncode != 0
        if cleanup_failed:
            raise RuntimeError("owned Docker resource cleanup failed")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--app-image", default="codygallery-sp01:aws-preflight-20261130")
    parser.add_argument("--db-image", default="postgres:17-alpine")
    args = parser.parse_args()
    try:
        report = run_rehearsal(args.output, args.app_image, args.db_image)
        print(json.dumps({k: report[k] for k in ("status", "row_count", "api_status",
                                                    "backup_bytes")}, ensure_ascii=False))
    except RuntimeError as exc:
        print(f"FAIL: {exc}")
        raise SystemExit(1) from None
