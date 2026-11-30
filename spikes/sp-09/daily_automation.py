"""SP-09 합성 백업의 일일 실행·7일 보관·누락 경고 계약.

운영 데이터 및 원격 저장소 구현이 아니다. 소유한 표식 파일이 있는 테스트
폴더만 사용하며, 실제 pg_dump 대신 일별 합성 바이트를 백업한다.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys

from boundary_contract import commit_backup, read_backup
from safety_manifest import (
    RecoveryBlocked, create_manifest, seven_day_retention, sha256,
    verify_manifest,
)


MARKER = ".sp09-synthetic-store"
MARKER_VALUE = "codygallery-sp09-test-only:v1\n"
DAY_NAME = re.compile(r"sp09-day-(\d{8})\Z")


def require_store(root: Path) -> None:
    """소유 표식 없는 위치에서 삭제/백업 동작을 중단한다."""
    if root.is_symlink() or not root.is_dir() or (root / MARKER).is_symlink():
        raise RecoveryBlocked("not_owned_synthetic_store")
    try:
        if (root / MARKER).read_text(encoding="utf-8") != MARKER_VALUE:
            raise RecoveryBlocked("not_owned_synthetic_store")
    except OSError:
        raise RecoveryBlocked("not_owned_synthetic_store") from None


def create_store(root: Path) -> None:
    if root.exists():
        raise RecoveryBlocked("store_already_exists")
    root.mkdir(parents=True)
    (root / MARKER).write_text(MARKER_VALUE, encoding="utf-8")


def fixture(day: date) -> tuple[bytes, list[dict], dict[str, bytes]]:
    """UTC 날짜마다 내용이 달라지는 비실제 DB 덤프·이미지 1개."""
    data = f"owned-synthetic-image-{day.isoformat()}".encode()
    images = {"img1.bin": data}
    rows = [{
        "id": 1, "owner_id": 1, "state": "visible", "image": "img1.bin",
        "image_sha256": sha256(data),
        "url_digest": sha256(b"https://synthetic.invalid/work"),
    }]
    return f"synthetic-non-postgres-payload:{day.isoformat()}".encode(), rows, images


def inventory(root: Path) -> list[date]:
    """표식 이외의 예상치 못한 파일/링크를 만나면 안전하게 중단한다."""
    dates = []
    for item in root.iterdir():
        if item.name in (MARKER,):
            continue
        match = DAY_NAME.fullmatch(item.name)
        if not match or item.is_symlink() or not item.is_dir():
            raise RecoveryBlocked("unexpected_storage_entry")
        try:
            day = datetime.strptime(match.group(1), "%Y%m%d").date()
        except ValueError:
            raise RecoveryBlocked("invalid_backup_day") from None
        dates.append(day)
    return dates


def monitor(root: Path, today: date) -> dict:
    require_store(root)
    days = inventory(root)
    retention = seven_day_retention(days, today)
    invalid = []
    for day_string in retention["keep"]:
        day = date.fromisoformat(day_string)
        if not check_backup(root / f"sp09-day-{day:%Y%m%d}", day):
            invalid.append(day_string)
    alerts = ([ "DAILY_BACKUP_MISSING" ] if retention["missing"] else [])
    if retention["expire"]:
        alerts.append("EXPIRED_BACKUP_PRESENT")
    if invalid:
        alerts.append("BACKUP_INTEGRITY_FAILED")
    return {
        "today": today.isoformat(),
        "present": len(days),
        "retained_days": retention["keep"],
        "expired_days": retention["expire"],
        "missing_days": retention["missing"],
        "invalid_days": invalid,
        "verified_days": len(retention["keep"]) - len(invalid),
        "health": "FAIL" if invalid else ("WARNING" if alerts else "PASS"),
        "alerts": alerts,
    }


def check_backup(path: Path, day: date) -> bool:
    """등록된 날짜의 합성 원본에 대해 DB·행·이미지 바이트를 다시 검증."""
    if path.is_symlink() or (path / "images").is_symlink() or any(
        (path / relative).is_symlink() for relative in (
            "manifest.json", "database.dump", "images/img1.bin"
        )
    ):
        return False
    try:
        manifest, dump, images = read_backup(path)
        expected_dump, rows, expected_images = fixture(day)
        expected_manifest = create_manifest(expected_dump, rows, expected_images, 1)
        if manifest != expected_manifest or dump != expected_dump:
            return False
        verify_manifest(manifest, dump, rows, images)
        return images == expected_images
    except (RecoveryBlocked, OSError, KeyError, TypeError, ValueError):
        return False


def run_daily(root: Path, today: date, *, fault: str | None = None) -> dict:
    require_store(root)
    lock_path = root / ".sp09-lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise RecoveryBlocked("backup_job_already_running") from None
    try:
        os.close(lock_fd)
        days = inventory_locked(root)
        if any(day > today for day in days):
            raise RecoveryBlocked("backup_history_from_future")
        dump, rows, images = fixture(today)
        manifest = create_manifest(dump, rows, images, 1)
        name = f"sp09-day-{today:%Y%m%d}"
        destination = root / name
        if not destination.exists():
            commit_backup(root, name, manifest, dump, rows, images, fault=fault)
            action = "CREATED"
        else:
            action = "ALREADY_VERIFIED"
        if not check_backup(destination, today):
            raise RecoveryBlocked("daily_backup_integrity_failed")

        # 모든 최근 백업이 검증되어야 성공으로 보고한다.
        existing_days = inventory_locked(root)
        if any(not check_backup(root / f"sp09-day-{day:%Y%m%d}", day)
               for day in existing_days if 0 <= (today - day).days < 7):
            raise RecoveryBlocked("existing_backup_integrity_failed")

        # 정상 백업 및 복원 가능성 검사 이후만 만료된 소유 번들을 정리한다.
        retention = seven_day_retention(inventory_locked(root), today)
        removed = []
        for expired in retention["expire"]:
            old_name = f"sp09-day-{date.fromisoformat(expired):%Y%m%d}"
            candidate = root / old_name
            if candidate.is_symlink() or not candidate.is_dir():
                raise RecoveryBlocked("unsafe_expired_backup_path")
            shutil.rmtree(candidate)
            removed.append(expired)
        state = monitor_locked(root, today)
        return {"status": "PASS", "action": action,
                "today": today.isoformat(), "removed_expired": removed,
                "backup_sha256": sha256(dump), "checks": {
                    "bundle_verified": True, "retention_verified": True},
                **state}
    finally:
        lock_path.unlink(missing_ok=True)


def inventory_locked(root: Path) -> list[date]:
    days = []
    for item in root.iterdir():
        if item.name == ".sp09-lock":
            continue
        if item.name == MARKER:
            continue
        match = DAY_NAME.fullmatch(item.name)
        if not match or item.is_symlink() or not item.is_dir():
            raise RecoveryBlocked("unexpected_storage_entry")
        try:
            days.append(datetime.strptime(match.group(1), "%Y%m%d").date())
        except ValueError:
            raise RecoveryBlocked("invalid_backup_day") from None
    return days


def monitor_locked(root: Path, today: date) -> dict:
    retention = seven_day_retention(inventory_locked(root), today)
    return {
        "retained_days": retention["keep"],
        "missing_days": retention["missing"],
        "alerts": ["DAILY_BACKUP_MISSING"] if retention["missing"] else [],
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["init", "backup", "monitor"])
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--day", type=date.fromisoformat)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    result: dict
    try:
        if args.mode == "init":
            create_store(args.store)
            result = {"status": "PASS", "mode": "init"}
        elif args.mode == "monitor":
            state = monitor(args.store, args.day or datetime.now(timezone.utc).date())
            result = {"status": state["health"], "mode": "monitor", **state}
        else:
            result = run_daily(args.store, args.day or datetime.now(timezone.utc).date())
    except (OSError, ValueError, RecoveryBlocked) as exc:
        result = {"status": "FAIL", "failure_code":
                  type(exc).__name__ + ":" + str(exc).splitlines()[0][:65]}
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                               encoding="utf-8")
    print(json.dumps({"status": result["status"], "alerts": result.get("alerts", []),
                      "failure_code": result.get("failure_code")}, ensure_ascii=False))
    return {"PASS": 0, "WARNING": 3}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
