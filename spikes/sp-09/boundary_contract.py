"""SP-09 합성 경계 실험: 원자적 백업 게시와 보관 만료 SQL.

별도 저장소/키 권한의 운영 구현이 아니다. 동일 개발 PC의 격리 폴더에서
장애를 주입하고 과거 스냅샷과 이미지 버전이 일치하는지 검증한다.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import time

from safety_manifest import (
    IMAGE_NAME, RecoveryBlocked, verify_manifest,
)


RETENTION_INTERVALS = {
    "click": "7 days",
    "error": "14 days",
    "report": "90 days",
    "audit": "1 year",
    "daily": "1 year",
}
BACKUP_NAME = re.compile(r"[A-Za-z0-9_-]+\Z")


def retention_cleanup_sql(now: datetime) -> str:
    """확정된 항목의 가상 UTC 시각 기준 정리. 신고 미처리는 보존한다."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("utc_clock_required")
    stamp = now.astimezone(timezone.utc).isoformat(timespec="microseconds")
    statements = ["BEGIN;"]
    for kind, interval in RETENTION_INTERVALS.items():
        resolved_only = " AND status='resolved'" if kind == "report" else ""
        statements.append(
            "DELETE FROM retention_records "
            f"WHERE category='{kind}'{resolved_only} "
            f"AND created_at < (TIMESTAMPTZ '{stamp}' - INTERVAL '{interval}');"
        )
    statements.append("COMMIT;")
    return "\n".join(statements)


def _write_file(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def commit_backup(storage: Path, name: str, manifest: dict, dump: bytes,
                  rows: list[dict], images: dict[str, bytes], *,
                  fault: str | None = None) -> Path:
    """검증된 파일 집합을 준비한 후 디렉터리 이름으로 일괄 게시한다.

    fault는 합성 권한 거부/저장공간 부족 주입점이다. 실제 스토리지 ACL을
    증명하지 않으며 staging이 남지 않는지만 확인한다.
    """
    verify_manifest(manifest, dump, rows, images)
    if not BACKUP_NAME.fullmatch(name):
        raise RecoveryBlocked("invalid_backup_name")
    destination = storage / name
    if destination.exists():
        raise RecoveryBlocked("backup_already_committed")
    if not storage.is_dir():
        raise RecoveryBlocked("backup_storage_unavailable")
    try:
        with tempfile.TemporaryDirectory(prefix="staging-", dir=storage) as stage:
            staging = Path(stage)
            (staging / "images").mkdir()
            _write_file(staging / "database.dump", dump)
            for image_name, data in sorted(images.items()):
                _write_file(staging / "images" / image_name, data)
                if fault == "disk_full_after_image":
                    raise OSError(28, "injected_disk_full")
            if fault == "denied_before_commit":
                raise PermissionError(13, "injected_storage_denied")
            _write_file(staging / "manifest.json", json.dumps(
                manifest, sort_keys=True,
            ).encode("utf-8"))
            for retry in range(4):
                try:
                    os.replace(staging, destination)
                    break
                except PermissionError as exc:
                    if (os.name != "nt" or getattr(exc, "winerror", None) not in (5, 32)
                            or retry == 3):
                        raise
                    # Windows 파일 검사기에서 발생하는 일시적 디렉터리 잠금만 재시도.
                    time.sleep(0.05 * (retry + 1))
    except OSError:
        raise RecoveryBlocked("backup_storage_write_failed") from None
    return destination


def read_backup(path: Path, *, denied: bool = False) -> tuple[dict, bytes, dict[str, bytes]]:
    """복구 시 보관 폴더·객체 접근 실패는 안전하게 중단한다."""
    if denied:
        raise RecoveryBlocked("backup_storage_access_denied")
    try:
        manifest = json.loads((path / "manifest.json").read_bytes())
        entries = manifest["images"]
        if not isinstance(entries, list) or any(
            not isinstance(item, dict) or not isinstance(item.get("name"), str)
            or not IMAGE_NAME.fullmatch(item["name"]) for item in entries
        ):
            raise RecoveryBlocked("invalid_image_manifest")
        images = {item["name"]: (path / "images" / item["name"]).read_bytes()
                  for item in entries}
        if set(images) != {p.name for p in (path / "images").iterdir()}:
            raise RecoveryBlocked("unexpected_backup_image")
        dump = (path / "database.dump").read_bytes()
        return manifest, dump, images
    except (OSError, ValueError, KeyError, TypeError):
        raise RecoveryBlocked("backup_storage_unavailable") from None
