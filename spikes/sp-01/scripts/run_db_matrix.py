"""실제 로컬 PostgreSQL과 Django의 연결 및 정지 조건을 검증한다."""
import argparse
import csv
import json
import os
import secrets
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
import httpx
from local_static import static_server
from check_static_links import check_links
from measure_http import measure

PG_IMAGE = "postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73"

def docker(*args, env=None, check=True):
    result = subprocess.run(["docker", *args], env=env, capture_output=True, text=True, timeout=90)
    if check and result.returncode:
        raise RuntimeError("Docker operation failed: " + args[0])
    return result

def wait_pg(name):
    for _ in range(60):
        if docker("exec", name, "pg_isready", "-U", "spike", "-d", "spike", check=False).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError("PostgreSQL readiness timeout")

def wait_app(client, base):
    for _ in range(40):
        try:
            response = client.get(base+"/readyz/")
            if response.status_code == 200 and response.json().get("status") == "ready":
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("Django readiness timeout")

def write_rows(path, rows, fields):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            stream.flush()

def active_samples(client, base, route, marker, count):
    for i in range(1,count+1):
        started = datetime.now(timezone.utc).isoformat()
        yield {"started_at_utc": started, "sample": i, "condition": route,
               **measure(client, base+route, marker)}

def outage_samples(client, base, count=5):
    for i in range(1, count+1):
        for route, expected_status, marker in (("/readyz/",503,b'"unavailable"'),
                                                ("/healthz/",200,b'"ok"'),
                                                ("/probe/",200,b'id="probe"')):
            started = datetime.now(timezone.utc).isoformat()
            tick = time.perf_counter()
            row = {"started_at_utc": started, "sample": i, "route": route,
                   "expected_http_status": expected_status, "outcome": "error"}
            try:
                response = client.get(base+route)
                row["http_status"] = response.status_code
                row["server_timing"] = response.headers.get("Server-Timing","")
                row["server_utc"] = response.headers.get("X-Spike-Server-UTC","")
                row["outcome"] = ("ok" if response.status_code == expected_status
                                  and marker in response.content
                                  and response.headers.get("X-Spike") == "codygallery-sp01"
                                  else "invalid_response")
            except httpx.TimeoutException:
                row["outcome"] = "timeout"
            except httpx.HTTPError:
                row["outcome"] = "transport_error"
            row["duration_ms"] = (time.perf_counter()-tick)*1000
            yield row

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", default="codygallery-sp01:local-002")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    network = "codygallery-sp01-local-002-net"
    pg = "codygallery-sp01-local-002-pg"
    app = "codygallery-sp01-local-002-app"
    # 이름 충돌 시 기존 리소스에 영향을 주지 않는다.
    if docker("network", "inspect", network, check=False).returncode == 0:
        raise RuntimeError("Experiment network already exists")
    for name in (pg,app):
        if docker("container","inspect",name,check=False).returncode == 0:
            raise RuntimeError("Experiment container already exists")
    state = {"postgres_image":PG_IMAGE, "app_image_id":docker("image","inspect",args.image,"--format","{{.Id}}").stdout.strip()}
    created = []
    network_created = False
    status = 1
    try:
        docker("network","create",network)
        network_created = True
        password = secrets.token_hex(24)
        env = dict(os.environ, POSTGRES_PASSWORD=password)
        docker("run","-d","--rm","--name",pg,"--network",network,
               "--env","POSTGRES_PASSWORD","--env","POSTGRES_USER=spike",
               "--env","POSTGRES_DB=spike",PG_IMAGE,env=env)
        created.append(pg)
        wait_pg(pg)
        state["postgres_version"] = docker("exec",pg,"postgres","--version").stdout.strip()
        env = dict(os.environ, DATABASE_URL=f"postgresql://spike:{password}@{pg}:5432/spike?sslmode=disable")
        docker("run","-d","--rm","--name",app,"--network",network,
               "-p","127.0.0.1::8000","--env","DATABASE_URL",args.image,env=env)
        created.append(app)
        port = docker("port",app,"8000/tcp").stdout.strip()
        if not port.startswith("127.0.0.1:") or not port[10:].isdigit():
            raise RuntimeError("Unexpected port binding")
        base = "http://"+port
        state["app_uid"] = docker("exec",app,"id","-u").stdout.strip()
        with httpx.Client(timeout=15,trust_env=False) as client, static_server() as static:
            wait_app(client,base)
            http_fields = ["started_at_utc","sample","condition","http_status","headers_ms","duration_ms","outcome","server_timing","server_utc"]
            for route, marker in (("/probe/",'id="probe"'),("/readyz/",'"ready"')):
                write_rows(out/(route.strip("/")+"-postgres-awake.csv"),active_samples(client,base,route,marker,30),http_fields)
            docker("stop",pg)
            created.remove(pg)
            state["postgres_off_verified"] = docker("container","inspect",pg,check=False).returncode != 0
            if not state["postgres_off_verified"]:
                raise RuntimeError("PostgreSQL OFF not confirmed")
            write_rows(out/"postgres-off-http.csv",outage_samples(client,base),
                       ["started_at_utc","sample","route","expected_http_status","http_status","server_timing","server_utc","duration_ms","outcome"])
            link_fields = ["started_at_utc","page","sample","http_status","cards","destination","outcome"]
            write_rows(out/"postgres-off-links.csv",check_links(static),link_fields)
            docker("stop",app)
            created.remove(app)
            state["app_off_verified"] = docker("container","inspect",app,check=False).returncode != 0
            if not state["app_off_verified"]:
                raise RuntimeError("Django OFF not confirmed")
            try:
                client.get(base+"/healthz/",timeout=2)
            except httpx.TransportError:
                state["app_http_unavailable"] = True
            else:
                raise RuntimeError("Django HTTP still responds")
            write_rows(out/"backend-off-links.csv",check_links(static),link_fields)
        status = 0
    finally:
        failures = []
        for name in reversed(created):
            if docker("stop",name,check=False).returncode:
                failures.append(name)
        if network_created and docker("network","rm",network,check=False).returncode:
            failures.append(network)
        state["cleanup_failures"] = failures
        state["completed"] = status == 0 and not failures
        (out/"db-environment.json").write_text(json.dumps(state,indent=2)+"\n",encoding="utf-8")
        if failures:
            raise RuntimeError("Experiment cleanup failed")

if __name__ == "__main__":
    main()
