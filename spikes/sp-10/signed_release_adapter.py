"""SP-09 서명 원장을 SP-10 합성 로컬 공개·롤백 게이트에 연결한다.

실험용 어댑터다. 외부에 보존된 신뢰 하한과 서명 키를 호출자가 제공해야 하며,
공급자 CDN·원격 스토리지·실서비스 DB의 원자적 공개는 구현하지 않는다.
"""

from __future__ import annotations

from hashlib import sha256
import json
import re
from pathlib import Path
import subprocess
import sys
from typing import Callable

from release_gate import (
    FILES, ReleaseBlocked, SyntheticReleaseStore, _check_catalog, _file_digest,
)

SP09 = Path(__file__).resolve().parents[1] / "sp-09"
if str(SP09) not in sys.path:
    sys.path.insert(0, str(SP09))

from safety_manifest import RecoveryBlocked  # noqa: E402
from trusted_checkpoint import load  # noqa: E402


class SignedReleaseAdapter:
    """요청마다 서명 원장·안전 하한·실제 스키마를 확인한 뒤에만 공개한다."""

    def __init__(self, store: SyntheticReleaseStore, *, ledger: Path,
                 anchor: Path, secret: bytes, minimum_sequence: int,
                 minimum_public_generation: int,
                 expected_database_identity: str,
                 database_state: Callable[[], tuple[str, int]]):
        self.store = store
        self.ledger = ledger
        self.anchor = anchor
        self.secret = secret
        self.minimum_sequence = minimum_sequence
        self.minimum_public_generation = minimum_public_generation
        if not isinstance(expected_database_identity, str) or not re.fullmatch(r"[0-9a-f]{32}", expected_database_identity):
            raise ReleaseBlocked("database_identity_unavailable")
        self.expected_database_identity = expected_database_identity
        self.database_state = database_state

    def _verified_state(self, files: dict[str, bytes]) -> tuple[int, frozenset[str], int]:
        record, _ = load(
            self.ledger, self.anchor, self.secret,
            minimum_sequence=self.minimum_sequence,
            minimum_public_generation=self.minimum_public_generation,
        )
        # 서명 이벤트에는 URL 원문 대신 SHA-256이 들어 있다. 실제 후보의 URL과
        # 비교하되, 일치 여부와 무관하게 모든 HTML/JSON 링크를 함께 검증한다.
        _check_catalog(files, frozenset())
        entries = json.loads(files["catalog.json"])
        blocked_digests = {
            item["url_digest"] for item in record["events"]
            if item["kind"] == "block_url"
        }
        blocked_urls = frozenset(
            item["url"] for item in entries
            if sha256(item["url"].encode("utf-8")).hexdigest() in blocked_digests
        )
        _check_catalog(files, blocked_urls)
        # 같은 읽기에서 대상 신원과 스키마를 얻어 동일 버전의 다른 DB를 거부한다.
        state = self.database_state()
        if not isinstance(state, tuple) or len(state) != 2:
            raise ReleaseBlocked("database_identity_unavailable")
        identity, version = state
        if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{32}", identity):
            raise ReleaseBlocked("database_identity_unavailable")
        if identity != self.expected_database_identity:
            raise ReleaseBlocked("database_identity_mismatch")
        if type(version) is not int or version < 1:
            raise ReleaseBlocked("schema_unavailable")
        return record["sequence"], blocked_urls, version

    def promote(self, files: dict[str, bytes], manifest: dict, receipt: dict,
                *, trusted_commit: str, smoke_ok: bool) -> dict:
        sequence, blocked_urls, version = self._verified_state(files)
        return self.store.promote(
            files, manifest, receipt, trusted_commit=trusted_commit,
            trusted_safety_sequence=sequence, blocked_urls=blocked_urls,
            schema_version=version, smoke_ok=smoke_ok,
        )

    def route(self, path: str) -> tuple[int, bytes, str]:
        if path not in ("/", "/index.html", "/catalog.json"):
            return 404, b"", "text/plain"
        try:
            active = self.store.active()
            if active is None:
                raise ReleaseBlocked("active_state_missing")
            folder = self.store.root / "releases" / active["artifact_sha256"]
            files = {name: (folder / name).read_bytes() for name in FILES}
            if _file_digest(files) != active["artifact_sha256"]:
                raise ReleaseBlocked("active_artifact_changed_during_read")
            sequence, _, version = self._verified_state(files)
            if active["safety_sequence"] != sequence:
                raise ReleaseBlocked("active_safety_not_current")
            if not active["schema_min"] <= version <= active["schema_max"]:
                raise ReleaseBlocked("active_schema_incompatible")
        except (RecoveryBlocked, ReleaseBlocked, OSError, ValueError,
                KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
            return 503, b"maintenance", "text/plain"
        name = "catalog.json" if path == "/catalog.json" else "index.html"
        return 200, files[name], "application/json" if name.endswith(".json") else "text/html"
