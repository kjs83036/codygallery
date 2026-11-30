"""SP-09 합성 백업 manifest와 별도 최신 안전 기록의 공개 차단 계약.

운영 데이터/비밀을 입력받는 구현이 아니라 검증용으로 한정한다.
백업과 별도로 보관된 신뢰 가능한 안전 상태가 없으면 공개 후보를 만들지 않는다.
"""

from __future__ import annotations

from datetime import date, timedelta
import hashlib
import hmac
import json
import re


FORMAT_VERSION = 1
IMAGE_NAME = re.compile(r"img[1-9][0-9]*\.bin\Z")
HEX_DIGEST = re.compile(r"[a-f0-9]{64}\Z")
EVENTS = {"hide_work", "delete_work", "delete_owner", "block_url"}


class RecoveryBlocked(Exception):
    """복구 공개 중단 사유. 원시 데이터나 비밀값을 담지 않는다."""


def stable_bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _valid_images(images: dict[str, bytes]) -> None:
    if not images or any(not IMAGE_NAME.fullmatch(name) or not isinstance(data, bytes)
                         for name, data in images.items()):
        raise RecoveryBlocked("invalid_image_set")


def verify_image_bindings(rows: list[dict], images: dict[str, bytes]) -> None:
    """DB 스냅샷에 고정된 이미지 SHA와 백업된 바이트의 동일성을 확인한다."""
    if not rows or any(not isinstance(row, dict) or row.get("image") not in images
                       for row in rows):
        raise RecoveryBlocked("image_reference_missing")
    for row in rows:
        digest = row.get("image_sha256")
        if not isinstance(digest, str) or not HEX_DIGEST.fullmatch(digest):
            raise RecoveryBlocked("image_digest_missing")
        if not hmac.compare_digest(digest, sha256(images[row["image"]])):
            raise RecoveryBlocked("image_reference_digest_mismatch")


def create_manifest(dump: bytes, rows: list[dict], images: dict[str, bytes],
                    generation: int) -> dict:
    if not dump or not isinstance(generation, int) or generation < 1:
        raise RecoveryBlocked("invalid_backup_input")
    _valid_images(images)
    verify_image_bindings(rows, images)
    return {
        "format": FORMAT_VERSION,
        "generation": generation,
        "db": {"bytes": len(dump), "sha256": sha256(dump),
               "rows_sha256": sha256(stable_bytes(rows))},
        "images": [
            {"name": name, "bytes": len(data), "sha256": sha256(data)}
            for name, data in sorted(images.items())
        ],
    }


def verify_manifest(manifest: dict, dump: bytes, rows: list[dict],
                    images: dict[str, bytes]) -> None:
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT_VERSION:
        raise RecoveryBlocked("invalid_manifest_version")
    if set(manifest) != {"format", "generation", "db", "images"}:
        raise RecoveryBlocked("invalid_manifest_structure")
    generation = manifest.get("generation")
    if type(generation) is not int or generation < 1:
        raise RecoveryBlocked("invalid_manifest_generation")
    _valid_images(images)
    db = manifest.get("db")
    if (not isinstance(db, dict) or
            set(db) != {"bytes", "sha256", "rows_sha256"} or
            db.get("bytes") != len(dump) or (
        not hmac.compare_digest(str(db.get("sha256")), sha256(dump))
    )):
        raise RecoveryBlocked("backup_dump_mismatch")
    if not hmac.compare_digest(str(db.get("rows_sha256")),
                               sha256(stable_bytes(rows))):
        raise RecoveryBlocked("backup_rows_mismatch")
    entries = manifest.get("images")
    if not isinstance(entries, list) or len(entries) != len(images):
        raise RecoveryBlocked("image_manifest_mismatch")
    if any(not isinstance(entry, dict) or
           set(entry) != {"name", "bytes", "sha256"} for entry in entries):
        raise RecoveryBlocked("image_manifest_mismatch")
    if sorted(images) != sorted(entry.get("name", "") for entry in entries):
        raise RecoveryBlocked("image_manifest_mismatch")
    for entry in entries:
        if (not isinstance(entry, dict) or
                entry["bytes"] != len(images[entry["name"]]) or
                not hmac.compare_digest(str(entry.get("sha256")),
                                        sha256(images[entry["name"]]))):
            raise RecoveryBlocked("image_checksum_mismatch")
    verify_image_bindings(rows, images)


def validate_events(events: object) -> None:
    if not isinstance(events, list) or not events:
        raise RecoveryBlocked("safety_events_missing")
    seen = set()
    for event in events:
        if not isinstance(event, dict) or event.get("kind") not in EVENTS:
            raise RecoveryBlocked("invalid_safety_event")
        kind = event["kind"]
        key = "url_digest" if kind == "block_url" else (
            "owner_id" if kind == "delete_owner" else "work_id"
        )
        value = event.get(key)
        if kind == "block_url":
            if not isinstance(value, str) or not HEX_DIGEST.fullmatch(value):
                raise RecoveryBlocked("invalid_block_fingerprint")
        elif type(value) is not int or value <= 0:
            raise RecoveryBlocked("invalid_safety_identifier")
        if set(event) != {"kind", key} or (kind, value) in seen:
            raise RecoveryBlocked("invalid_or_duplicate_safety_event")
        seen.add((kind, value))


def sign_safety_record(events: list[dict], sequence: int, secret: bytes) -> dict:
    validate_events(events)
    if type(sequence) is not int or sequence <= 0 or len(secret) < 24:
        raise RecoveryBlocked("invalid_safety_signing_input")
    payload = {"format": FORMAT_VERSION, "sequence": sequence, "events": events}
    return {**payload, "signature": hmac.new(
        secret, stable_bytes(payload), hashlib.sha256,
    ).hexdigest()}


def verify_safety_record(record: dict | None, secret: bytes,
                         required_sequence: int) -> None:
    if not isinstance(record, dict):
        raise RecoveryBlocked("safety_record_missing")
    if record.get("format") != FORMAT_VERSION:
        raise RecoveryBlocked("invalid_safety_record_version")
    sequence = record.get("sequence")
    if type(sequence) is not int or sequence < required_sequence:
        raise RecoveryBlocked("safety_record_stale")
    payload = {key: record[key] for key in ("format", "sequence", "events")
               if key in record}
    sig = record.get("signature")
    if not isinstance(sig, str) or not HEX_DIGEST.fullmatch(sig):
        raise RecoveryBlocked("invalid_safety_signature")
    expected = hmac.new(secret, stable_bytes(payload), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise RecoveryBlocked("safety_signature_mismatch")
    if set(record) != {"format", "sequence", "events", "signature"}:
        raise RecoveryBlocked("safety_record_extra_fields")
    validate_events(record["events"])


def reconcile_sql(events: list[dict]) -> str:
    """검증된 정수·SHA-256 식별자만 SQL에 사용하고 하나의 트랜잭션으로 반영."""
    validate_events(events)
    updates = ["BEGIN;"]
    for event in events:
        kind = event["kind"]
        if kind == "hide_work":
            updates.append(f"UPDATE works SET state='hidden' WHERE id={event['work_id']};")
        elif kind == "delete_work":
            updates.append(f"DELETE FROM works WHERE id={event['work_id']};")
        elif kind == "delete_owner":
            updates.append(f"DELETE FROM owners WHERE id={event['owner_id']};")
        elif kind == "block_url":
            digest = event["url_digest"]
            updates.append(
                f"INSERT INTO url_blocks(url_digest) VALUES ('{digest}') "
                "ON CONFLICT DO NOTHING;"
            )
            updates.append("UPDATE works SET state='hidden' "
                           "WHERE url_digest IN (SELECT url_digest FROM url_blocks);")
    updates.append("COMMIT;")
    return "\n".join(updates)


def build_public_candidate(rows: list[dict], owners: list[int],
                           blocked: list[str], backup_generation: int,
                           record: dict, secret: bytes, *,
                           required_safety_sequence: int,
                           last_public_generation: int,
                           images: dict[str, bytes]) -> dict:
    """복구 DB에서 안전 상태를 확인한 뒤 새 세대의 공개 행과 이미지 목록만 생성."""
    verify_safety_record(record, secret, required_safety_sequence)
    events = record["events"]
    work_by_id = {row["id"]: row for row in rows}
    if len(work_by_id) != len(rows):
        raise RecoveryBlocked("duplicate_restored_work")
    for event in events:
        kind = event["kind"]
        if kind == "hide_work":
            row = work_by_id.get(event["work_id"])
            if row is not None and row["state"] != "hidden":
                raise RecoveryBlocked("hidden_work_reexposed")
        elif kind == "delete_work":
            if event["work_id"] in work_by_id:
                raise RecoveryBlocked("deleted_work_reexposed")
        elif kind == "delete_owner":
            if event["owner_id"] in owners or any(
                row["owner_id"] == event["owner_id"] for row in rows
            ):
                raise RecoveryBlocked("deleted_owner_reexposed")
        elif kind == "block_url":
            if event["url_digest"] not in blocked:
                raise RecoveryBlocked("url_block_missing")
    public = [row for row in rows if row["state"] == "visible"]
    if any(
        row["url_digest"] in blocked or row["image"] not in images
        or row["owner_id"] not in owners for row in public
    ):
        raise RecoveryBlocked("unsafe_public_reference")
    next_generation = max(backup_generation, record["sequence"],
                          last_public_generation) + 1
    if next_generation <= last_public_generation:
        raise RecoveryBlocked("public_generation_not_monotonic")
    return {
        "generation": next_generation,
        "safety_sequence": record["sequence"],
        "works": [row["id"] for row in public],
        "images": sorted({row["image"] for row in public}),
    }


def seven_day_retention(days: list[date], today: date) -> dict:
    """가상 시계 기준 오늘을 포함한 최근 일별 백업 7개를 계산한다."""
    if len(set(days)) != len(days) or any(day > today for day in days):
        raise RecoveryBlocked("invalid_backup_history")
    current = {today - timedelta(days=offset) for offset in range(7)}
    existing = set(days)
    return {
        "keep": sorted(day.isoformat() for day in existing & current),
        "expire": sorted(day.isoformat() for day in existing - current),
        "missing": sorted(day.isoformat() for day in current - existing),
    }
