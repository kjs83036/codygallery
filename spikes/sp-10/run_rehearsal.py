"""SP-10 합성 릴리스 CI 영수증·로컬 HTTP smoke·안전 롤백 리허설.

실제 GitHub Actions 영수증을 조회하지 않는 로컬 증거다. HTTP 서버는
127.0.0.1의 일회용 포트만 사용하며 Cloudflare/AWS 배포를 변경하지 않는다.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

from release_gate import (
    ReleaseBlocked, SyntheticReleaseStore, _check_catalog,
    make_artifact, make_candidate,
)


V1 = [{"name": "이전 합성 작품", "url": "https://example.invalid/removed"}]
V2 = [{"name": "새 합성 작품", "url": "https://example.invalid/active"}]
REMOVED_URL = V1[0]["url"]
COMMIT_V2 = "b" * 40


def _mock_ci(commit: str, digest: str, *, run_id: str, ok=True) -> dict:
    """실제 CI 서비스가 제공하지 않은 결과를 실증으로 표기하지 않는다."""
    return {
        "head_sha": commit,
        "artifact_sha256": digest,
        "run_id": run_id,
        "conclusion": "success" if ok else "failure",
        "checks": {
            "unit": "success" if ok else "failure",
            "security": "success", "safety": "success",
        },
    }


@contextmanager
def local_http(route):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, message, *args):
            pass

        def do_GET(self):
            status, body, content_type = route(self.path)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    runner = Thread(target=server.serve_forever, daemon=True)
    runner.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        runner.join(timeout=5)


def request(base: str, path: str) -> tuple[int, bytes, dict]:
    try:
        with urlopen(base + path, timeout=3) as response:
            return response.status, response.read(), dict(response.headers)
    except HTTPError as error:
        with error:
            return error.code, error.read(), dict(error.headers)


def _static(files: dict[str, bytes]):
    def route(path):
        if path not in ("/", "/index.html", "/catalog.json"):
            return 404, b"", "text/plain"
        key = "catalog.json" if path == "/catalog.json" else "index.html"
        return 200, files[key], "application/json" if key.endswith(".json") else "text/html"
    return route


class LocalService:
    """활성 포인터와 외부에서 제공한 최신 안전 상태를 매 요청 때 재검증."""

    def __init__(self, store: SyntheticReleaseStore):
        self.store = store
        self.safety_sequence = 10
        self.blocked_urls = frozenset()
        self.maintenance = False

    def route(self, path: str):
        if path not in ("/", "/index.html", "/catalog.json"):
            return 404, b"", "text/plain"
        if self.maintenance:
            return 503, b"maintenance", "text/plain"
        try:
            active = self.store.active()
            if active is None or active["safety_sequence"] != self.safety_sequence:
                raise ReleaseBlocked("active_safety_not_current")
            folder = self.store.root / "releases" / active["artifact_sha256"]
            files = {key: (folder / key).read_bytes()
                     for key in ("index.html", "catalog.json")}
            _check_catalog(files, self.blocked_urls)
        except (ReleaseBlocked, OSError, KeyError, ValueError):
            return 503, b"maintenance", "text/plain"
        key = "catalog.json" if path == "/catalog.json" else "index.html"
        return 200, files[key], "application/json" if key.endswith(".json") else "text/html"


def run(output: Path) -> dict:
    if output.exists():
        raise ValueError("evidence_path_already_exists")
    git_sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True,
        timeout=10, check=True,
    ).stdout.strip()
    result = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "IN_PROGRESS",
        "scope": "synthetic local HTTP release, mock CI receipt, no actual deployment",
        "ci_receipt_is_provider_verified": False,
        "actual_remote_deploy": False,
        "real_schema_migration": False,
        "real_external_safety_anchor": False,
        "checks": [],
    }

    def record(case: str, success: bool):
        result["checks"].append({"case": case, "pass": bool(success)})

    def denied(action, code: str) -> bool:
        try:
            action()
        except ReleaseBlocked as exc:
            return str(exc) == code
        return False

    with tempfile.TemporaryDirectory(prefix="codygallery-sp10-") as temp:
        store = SyntheticReleaseStore(Path(temp) / "deployments")
        service = LocalService(store)
        files1 = make_artifact(V1)
        sha1 = git_sha
        manifest1 = make_candidate(
            files1, commit=sha1, safety_sequence=10,
            schema_min=1, schema_max=3,
        )
        receipt1 = _mock_ci(
            sha1, manifest1["artifact_sha256"], run_id="mock-sp10-v1",
        )
        with local_http(_static(files1)) as stage:
            code, body, headers = request(stage, "/")
            record("real_local_http_smoke_before_activation",
                   code == 200 and body == files1["index.html"]
                   and headers.get("Cache-Control") == "no-store")
        store.promote(
            files1, manifest1, receipt1, trusted_commit=sha1,
            trusted_safety_sequence=10, blocked_urls=frozenset(),
            schema_version=2, smoke_ok=True,
        )
        with local_http(service.route) as url:
            code, html, _ = request(url, "/")
            record("active_manifest_http_digest_matches",
                   code == 200 and sha256(html).digest() ==
                   sha256(files1["index.html"]).digest())
            code, json_bytes, _ = request(url, "/catalog.json")
            record("active_catalog_matches_fixture",
                   code == 200 and json.loads(json_bytes) == V1)
            code, _, _ = request(url, "/snapshots/old/index.html")
            record("old_direct_snapshot_url_inaccessible", code == 404)
            service.safety_sequence = 11
            service.blocked_urls = frozenset({REMOVED_URL})
            code, _, _ = request(url, "/")
            record("emergency_safety_change_fails_closed", code == 503)
            active_before = store.active()
            record("old_release_rejected_after_safety_upgrade", denied(
                lambda: store.promote(
                    files1, manifest1, receipt1, trusted_commit=sha1,
                    trusted_safety_sequence=11,
                    blocked_urls=service.blocked_urls,
                    schema_version=2, smoke_ok=True,
                ), "safety_sequence_stale"))
            record("failed_ci_blocks_activation", denied(
                lambda: store.promote(
                    files1, manifest1, _mock_ci(
                        sha1, manifest1["artifact_sha256"],
                        run_id="mock-sp10-failure", ok=False),
                    trusted_commit=sha1, trusted_safety_sequence=11,
                    blocked_urls=service.blocked_urls, schema_version=2,
                    smoke_ok=True,
                ), "required_ci_failed"))
            files2 = make_artifact(V2)
            manifest2 = make_candidate(
                files2, commit=COMMIT_V2, safety_sequence=11,
                schema_min=2, schema_max=3,
            )
            receipt2 = _mock_ci(
                COMMIT_V2, manifest2["artifact_sha256"],
                run_id="mock-sp10-v2",
            )
            record("wrong_tested_commit_blocks_activation", denied(
                lambda: store.promote(
                    files2, manifest2, receipt2,
                    trusted_commit=sha1, trusted_safety_sequence=11,
                    blocked_urls=service.blocked_urls, schema_version=2,
                    smoke_ok=True,
                ), "untested_commit"))
            with local_http(_static(files2)) as stage:
                code, body, _ = request(stage, "/catalog.json")
                record("new_stage_http_smoke", code == 200 and json.loads(body) == V2)
            store.promote(
                files2, manifest2, receipt2,
                trusted_commit=COMMIT_V2, trusted_safety_sequence=11,
                blocked_urls=service.blocked_urls,
                schema_version=2, smoke_ok=True,
            )
            code, body, _ = request(url, "/catalog.json")
            record("safe_new_generation_served", code == 200 and json.loads(body) == V2)
            record("stale_rollback_not_activated", denied(
                lambda: store.promote(
                    files1, manifest1, receipt1, trusted_commit=sha1,
                    trusted_safety_sequence=10, blocked_urls=service.blocked_urls,
                    schema_version=2, smoke_ok=True,
                ), "blocked_url_reexposed"))
            bad_schema = make_candidate(
                files1, commit=sha1, safety_sequence=11,
                schema_min=1, schema_max=1,
            )
            bad_ci = _mock_ci(
                sha1, bad_schema["artifact_sha256"],
                run_id="mock-sp10-old-schema",
            )
            record("incompatible_schema_rollback_denied", denied(
                lambda: store.promote(
                    files1, bad_schema, bad_ci, trusted_commit=sha1,
                    trusted_safety_sequence=11, blocked_urls=service.blocked_urls,
                    schema_version=2, smoke_ok=True,
                ), "schema_incompatible"))
            record("active_pointer_unchanged_after_failed_rollbacks",
                   store.active() == manifest2 and active_before == manifest1)
            service.maintenance = True
            code, _, _ = request(url, "/")
            record("maintenance_returns_503", code == 503)
            service.maintenance = False
            code, _, _ = request(url, "/")
            record("only_verified_generation_recovers_from_maintenance",
                   code == 200 and store.active() == manifest2)
        result["synthetic_active_artifact_sha256"] = manifest2["artifact_sha256"]
        result["synthetic_tested_commit"] = COMMIT_V2
        result["real_local_git_head"] = git_sha
        result["status"] = (
            "PASS" if all(row["pass"] for row in result["checks"]) else "FAIL"
        )
    result["temp_fixture_cleanup_confirmed"] = not Path(temp).exists()
    if not result["temp_fixture_cleanup_confirmed"]:
        result["status"] = "FAIL_CLEANUP"
    result["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return result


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
        "cleanup": result["temp_fixture_cleanup_confirmed"],
    }, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
