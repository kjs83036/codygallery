"""SP-10 합성 CI 영수증·불변 아티팩트·안전 롤백 사전 게이트.

P0 합성 로컬 실험 전용. 영수증의 출처를 증명하는 기능은 없으며, 호출자는
독립적으로 검증된 GitHub CI run/커밋/산출물 정보를 공급해야 한다.
Cloudflare·AWS·Neon 배포 또는 실제 서비스 권한 변경을 수행하지 않는다.
"""

from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4


SHA40 = re.compile(r"[0-9a-f]{40}\Z")
SHA64 = re.compile(r"[0-9a-f]{64}\Z")
RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
REQUIRED_CHECKS = ("unit", "security", "safety")
FILES = ("index.html", "catalog.json")


class ReleaseBlocked(RuntimeError):
    """조건 미충족 시 공개 포인터를 변경하지 않는 실패."""


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    ).encode("utf-8")


def _file_digest(files: dict[str, bytes]) -> str:
    if not isinstance(files, dict) or set(files) != set(FILES):
        raise ReleaseBlocked("artifact_files_invalid")
    digest = sha256(b"codygallery-sp10-artifact-v1\0")
    for name in FILES:
        body = files[name]
        if not isinstance(body, bytes) or len(body) > 1024 * 1024:
            raise ReleaseBlocked("artifact_files_invalid")
        digest.update(name.encode("ascii") + b"\0")
        digest.update(len(body).to_bytes(8, "big") + body)
    return digest.hexdigest()


def _check_catalog(files: dict[str, bytes], blocked_urls: frozenset[str]) -> None:
    try:
        catalog = json.loads(files["catalog.json"])
    except (ValueError, UnicodeDecodeError, TypeError, KeyError):
        raise ReleaseBlocked("catalog_invalid") from None
    if not isinstance(catalog, list):
        raise ReleaseBlocked("catalog_invalid")
    html_links = []
    seen = set()
    for item in catalog:
        if not isinstance(item, dict) or set(item) != {"name", "url"}:
            raise ReleaseBlocked("catalog_invalid")
        name, url = item["name"], item["url"]
        if (not isinstance(name, str) or not isinstance(url, str)
                or not name or len(name) > 100
                or not url.startswith("https://example.invalid/")
                or url in seen):
            raise ReleaseBlocked("catalog_invalid")
        if url in blocked_urls:
            raise ReleaseBlocked("blocked_url_reexposed")
        seen.add(url)
        html_links.append(
            '<li><a target="_blank" rel="noopener noreferrer" href="{}">{}</a></li>'.format(
                escape(url, quote=True), escape(name),
            )
        )
    expected = (
        '<!doctype html><html lang="ko"><meta charset="utf-8">'
        '<title>SP-10 합성 갤러리</title><main><ul>'
        + "".join(html_links) + '</ul></main></html>'
    ).encode("utf-8")
    if files["index.html"] != expected:
        raise ReleaseBlocked("catalog_html_mismatch")


def make_artifact(entries: list[dict]) -> dict[str, bytes]:
    """실제 외부 URL을 받지 않는 합성 release artifact 생성."""
    if not isinstance(entries, list):
        raise ReleaseBlocked("catalog_invalid")
    raw_catalog = _canonical(entries)
    # 먼저 url/HTML을 직접 구성하는 대신 동일 검증기를 통과시키도록 한다.
    html_links = []
    for item in entries:
        if not isinstance(item, dict) or set(item) != {"name", "url"}:
            raise ReleaseBlocked("catalog_invalid")
        if not isinstance(item["name"], str) or not isinstance(item["url"], str):
            raise ReleaseBlocked("catalog_invalid")
        html_links.append(
            '<li><a target="_blank" rel="noopener noreferrer" href="{}">{}</a></li>'.format(
                escape(item["url"], quote=True), escape(item["name"]),
            )
        )
    html = (
        '<!doctype html><html lang="ko"><meta charset="utf-8">'
        '<title>SP-10 합성 갤러리</title><main><ul>'
        + "".join(html_links) + '</ul></main></html>'
    ).encode("utf-8")
    files = {"index.html": html, "catalog.json": raw_catalog}
    _check_catalog(files, frozenset())
    return files


def make_candidate(files: dict[str, bytes], *, commit: str, safety_sequence: int,
                   schema_min: int, schema_max: int) -> dict:
    if not isinstance(commit, str) or not SHA40.fullmatch(commit):
        raise ReleaseBlocked("commit_invalid")
    if (type(safety_sequence) is not int or safety_sequence < 0
            or type(schema_min) is not int or type(schema_max) is not int
            or schema_min < 1 or schema_max < schema_min):
        raise ReleaseBlocked("release_manifest_invalid")
    return {
        "format": 1, "commit": commit, "artifact_sha256": _file_digest(files),
        "safety_sequence": safety_sequence,
        "schema_min": schema_min, "schema_max": schema_max,
    }


def validate_candidate(
    files: dict[str, bytes], manifest: dict, receipt: dict, *,
    trusted_commit: str, trusted_safety_sequence: int,
    blocked_urls: frozenset[str], schema_version: int, smoke_ok: bool,
) -> None:
    """검증된 외부 입력을 전달받았다는 가정하에 부분/실패 배포를 거절."""
    if not isinstance(manifest, dict) or set(manifest) != {
        "format", "commit", "artifact_sha256", "safety_sequence",
        "schema_min", "schema_max",
    } or type(manifest["format"]) is not int or manifest["format"] != 1:
        raise ReleaseBlocked("release_manifest_invalid")
    if (not isinstance(trusted_commit, str) or not SHA40.fullmatch(trusted_commit)
            or not isinstance(manifest["commit"], str)
            or not SHA40.fullmatch(manifest["commit"])
            or manifest["commit"] != trusted_commit):
        raise ReleaseBlocked("untested_commit")
    digest = _file_digest(files)
    if (not isinstance(manifest["artifact_sha256"], str)
            or not SHA64.fullmatch(manifest["artifact_sha256"])
            or digest != manifest["artifact_sha256"]):
        raise ReleaseBlocked("artifact_digest_mismatch")
    if not isinstance(receipt, dict) or set(receipt) != {
        "run_id", "head_sha", "artifact_sha256", "conclusion", "checks",
    }:
        raise ReleaseBlocked("required_ci_missing")
    if (not isinstance(receipt["run_id"], str)
            or not RUN_ID.fullmatch(receipt["run_id"])
            or receipt["conclusion"] != "success"):
        raise ReleaseBlocked("required_ci_failed")
    if (receipt["head_sha"] != trusted_commit
            or receipt["artifact_sha256"] != digest):
        raise ReleaseBlocked("ci_artifact_not_bound")
    checks = receipt["checks"]
    if not isinstance(checks, dict) or set(checks) != set(REQUIRED_CHECKS):
        raise ReleaseBlocked("required_ci_missing")
    if any(checks[name] != "success" for name in REQUIRED_CHECKS):
        raise ReleaseBlocked("required_ci_failed")
    if (type(trusted_safety_sequence) is not int or trusted_safety_sequence < 0
            or type(manifest["safety_sequence"]) is not int
            or manifest["safety_sequence"] != trusted_safety_sequence):
        raise ReleaseBlocked("safety_sequence_stale")
    if (type(schema_version) is not int or schema_version < 1
            or type(manifest["schema_min"]) is not int
            or type(manifest["schema_max"]) is not int
            or not manifest["schema_min"] <= schema_version <= manifest["schema_max"]):
        raise ReleaseBlocked("schema_incompatible")
    if type(smoke_ok) is not bool or not smoke_ok:
        raise ReleaseBlocked("smoke_not_verified")
    if not isinstance(blocked_urls, frozenset) or any(
            not isinstance(item, str) for item in blocked_urls):
        raise ReleaseBlocked("safety_state_unavailable")
    _check_catalog(files, blocked_urls)


@contextmanager
def _local_lock(root: Path):
    lock = root / ".activation-lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise ReleaseBlocked("activation_lock_unavailable") from None
    try:
        yield
    finally:
        lock.rmdir()


class SyntheticReleaseStore:
    """동일 프로세스·로컬 파일시스템의 합성 활성 포인터를 원자 교체."""

    def __init__(self, root: Path):
        self.root = root

    def active(self) -> dict | None:
        pointer = self.root / "active.json"
        if not pointer.exists():
            if (self.root / "releases").exists():
                raise ReleaseBlocked("active_state_missing")
            return None
        try:
            value = json.loads(pointer.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ReleaseBlocked("active_state_invalid") from None
        if (not isinstance(value, dict) or set(value) != {
                "format", "commit", "artifact_sha256", "safety_sequence",
                "schema_min", "schema_max",
            } or type(value["format"]) is not int or value["format"] != 1
                or not isinstance(value["artifact_sha256"], str)
                or not SHA64.fullmatch(value["artifact_sha256"])
                or not isinstance(value["commit"], str)
                or not SHA40.fullmatch(value["commit"])
                or type(value["safety_sequence"]) is not int
                or value["safety_sequence"] < 0
                or type(value["schema_min"]) is not int
                or type(value["schema_max"]) is not int
                or not 1 <= value["schema_min"] <= value["schema_max"]):
            raise ReleaseBlocked("active_state_invalid")
        releases = self.root / "releases" / value["artifact_sha256"]
        if not releases.is_dir():
            raise ReleaseBlocked("active_artifact_missing")
        try:
            files = {name: (releases / name).read_bytes() for name in FILES}
        except OSError:
            raise ReleaseBlocked("active_artifact_missing") from None
        if _file_digest(files) != value["artifact_sha256"]:
            raise ReleaseBlocked("active_artifact_tampered")
        return value

    def promote(self, files: dict[str, bytes], manifest: dict, receipt: dict, *,
                trusted_commit: str, trusted_safety_sequence: int,
                blocked_urls: frozenset[str], schema_version: int,
                smoke_ok: bool) -> dict:
        validate_candidate(
            files, manifest, receipt, trusted_commit=trusted_commit,
            trusted_safety_sequence=trusted_safety_sequence,
            blocked_urls=blocked_urls, schema_version=schema_version,
            smoke_ok=smoke_ok,
        )
        self.root.mkdir(parents=True, exist_ok=True)
        with _local_lock(self.root):
            previous = self.active()
            if previous and manifest["safety_sequence"] < previous["safety_sequence"]:
                raise ReleaseBlocked("safety_rollback")
            digest = manifest["artifact_sha256"]
            stored = self.root / "releases" / digest
            if stored.exists():
                if not stored.is_dir():
                    raise ReleaseBlocked("artifact_collision")
                existing = {name: (stored / name).read_bytes() for name in FILES}
                if existing != files:
                    raise ReleaseBlocked("artifact_collision")
            else:
                candidate = self.root / ("release-" + uuid4().hex + ".tmp")
                candidate.mkdir()
                try:
                    for name in FILES:
                        (candidate / name).write_bytes(files[name])
                    stored.parent.mkdir(exist_ok=True)
                    os.replace(candidate, stored)
                finally:
                    if candidate.exists():
                        shutil.rmtree(candidate)
            # 활성화는 포인터 하나의 원자 교체만 수행한다.
            tmp = self.root / ("active-" + uuid4().hex + ".tmp")
            try:
                tmp.write_bytes(_canonical(manifest))
                os.replace(tmp, self.root / "active.json")
            finally:
                tmp.unlink(missing_ok=True)
            if self.active() != manifest:
                raise ReleaseBlocked("activation_unverified")
            return manifest
