"""SP-09 합성 안전 원장: 서명된 연속 기록과 별도 신뢰 checkpoint 검증.

이 모듈은 운영용 비밀 관리·암호화·독립 스토리지/ACL을 구현하지 않는다.
키와 최소 신뢰 sequence는 반드시 백업·원장 외부에서 공급해야 한다.
동일 권한으로 원장과 checkpoint를 모두 되돌릴 수 있는 공격은 막지 못한다.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile

from safety_manifest import (
    RecoveryBlocked, sign_safety_record, stable_bytes, validate_events,
    verify_safety_record,
)


FORMAT = 1


def _hash(data: object) -> str:
    return hashlib.sha256(stable_bytes(data)).hexdigest()


def _seal(payload: dict, key: bytes) -> dict:
    if not isinstance(key, bytes) or len(key) < 24:
        raise RecoveryBlocked("checkpoint_key_unavailable")
    return {**payload, "signature": hmac.new(
        key, stable_bytes(payload), hashlib.sha256,
    ).hexdigest()}


def _verify(document: dict, required: set[str], key: bytes) -> None:
    if not isinstance(document, dict) or set(document) != required | {"signature"}:
        raise RecoveryBlocked("checkpoint_structure_invalid")
    signature = document.get("signature")
    if not isinstance(signature, str) or len(signature) != 64:
        raise RecoveryBlocked("checkpoint_signature_invalid")
    unsigned = {k: v for k, v in document.items() if k != "signature"}
    expected = _seal(unsigned, key)["signature"]
    if not hmac.compare_digest(signature, expected):
        raise RecoveryBlocked("checkpoint_signature_invalid")


def _read(path: Path) -> dict:
    if path.is_symlink():
        raise RecoveryBlocked("checkpoint_untrusted_path")
    try:
        content = path.read_bytes()
        if len(content) > 65536:
            raise RecoveryBlocked("checkpoint_oversized")
        document = json.loads(content)
    except (OSError, ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("checkpoint_missing_or_corrupt") from None
    if not isinstance(document, dict):
        raise RecoveryBlocked("checkpoint_structure_invalid")
    return document


def _entry_path(ledger: Path, sequence: int) -> Path:
    return ledger / f"safety-{sequence:012d}.json"


def _check_directories(ledger: Path, anchor: Path) -> None:
    if (not ledger.is_dir() or not anchor.is_dir()
            or ledger.is_symlink() or anchor.is_symlink()
            or ledger.resolve() == anchor.resolve()
            or ledger.resolve() in anchor.resolve().parents
            or anchor.resolve() in ledger.resolve().parents):
        raise RecoveryBlocked("checkpoint_storage_separation_invalid")


def _write_once(path: Path, document: dict) -> None:
    try:
        with path.open("xb") as stream:
            stream.write(stable_bytes(document))
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        raise RecoveryBlocked("checkpoint_storage_write_failed") from None


def _publish_anchor(anchor: Path, document: dict) -> None:
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix="pending-", dir=anchor, delete=False,
        ) as stream:
            path = Path(stream.name)
            stream.write(stable_bytes(document))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.replace(path, anchor / "head.json")
        finally:
            path.unlink(missing_ok=True)
    except OSError:
        raise RecoveryBlocked("checkpoint_anchor_write_failed") from None


def bootstrap(ledger: Path, anchor: Path, secret: bytes,
              events: list[dict], sequence: int, last_public_generation: int) -> None:
    """두 개의 비어 있는 격리 디렉터리에 초기 서명 기록을 게시한다."""
    _check_directories(ledger, anchor)
    if (list(ledger.iterdir()) or list(anchor.iterdir())
            or type(sequence) is not int or sequence < 1
            or type(last_public_generation) is not int or last_public_generation < 0):
        raise RecoveryBlocked("checkpoint_bootstrap_not_empty")
    validate_events(events)
    record = _seal({
        "format": FORMAT, "sequence": sequence, "previous_sha256": None,
        "last_public_generation": last_public_generation, "events": events,
    }, secret)
    _write_once(_entry_path(ledger, sequence), record)
    _publish_anchor(anchor, _seal({
        "format": FORMAT, "first_sequence": sequence, "sequence": sequence,
        "last_public_generation": last_public_generation,
        "record_sha256": _hash(record),
    }, secret))


def load(ledger: Path, anchor: Path, secret: bytes, *,
         minimum_sequence: int, minimum_public_generation: int) -> tuple[dict, int]:
    """checkpoint, 연속된 서명 기록, 외부 신뢰 high-water mark를 함께 검사."""
    _check_directories(ledger, anchor)
    if (type(minimum_sequence) is not int or minimum_sequence < 1
            or type(minimum_public_generation) is not int
            or minimum_public_generation < 0):
        raise RecoveryBlocked("checkpoint_trusted_floor_missing")
    head = _read(anchor / "head.json")
    _verify(head, {
        "format", "first_sequence", "sequence", "last_public_generation",
        "record_sha256",
    }, secret)
    first = head["first_sequence"]
    latest = head["sequence"]
    generation = head["last_public_generation"]
    if (head["format"] != FORMAT or type(first) is not int or first < 1
            or type(latest) is not int or latest < first
            or type(generation) is not int or generation < 0):
        raise RecoveryBlocked("checkpoint_header_invalid")
    if latest < minimum_sequence or generation < minimum_public_generation:
        raise RecoveryBlocked("checkpoint_rollback_detected")
    # 남는 기록도 거부: 마지막 checkpoint 게시가 실패했을 가능성이 있다.
    expected_names = {f"safety-{n:012d}.json" for n in range(first, latest + 1)}
    if {p.name for p in ledger.iterdir()} != expected_names:
        raise RecoveryBlocked("checkpoint_history_incomplete")
    if {p.name for p in anchor.iterdir()} != {"head.json"}:
        raise RecoveryBlocked("checkpoint_anchor_unexpected_file")
    previous_digest = None
    previous_generation = 0
    aggregate_events: list[dict] = []
    for sequence in range(first, latest + 1):
        record = _read(_entry_path(ledger, sequence))
        _verify(record, {
            "format", "sequence", "previous_sha256", "last_public_generation",
            "events",
        }, secret)
        if (record["format"] != FORMAT or type(record["sequence"]) is not int
                or record["sequence"] != sequence
                or record["previous_sha256"] != previous_digest
                or type(record["last_public_generation"]) is not int
                or record["last_public_generation"] < previous_generation):
            raise RecoveryBlocked("checkpoint_chain_invalid")
        validate_events(record["events"])
        aggregate_events.extend(record["events"])
        previous_digest = _hash(record)
        previous_generation = record["last_public_generation"]
    if previous_digest != head["record_sha256"] or previous_generation != generation:
        raise RecoveryBlocked("checkpoint_head_mismatch")
    validate_events(aggregate_events)
    verified = sign_safety_record(aggregate_events, latest, secret)
    verify_safety_record(verified, secret, minimum_sequence)
    return verified, generation


def append(ledger: Path, anchor: Path, secret: bytes, *,
           events: list[dict], sequence: int, last_public_generation: int,
           minimum_sequence: int, minimum_public_generation: int) -> None:
    """검증된 기존 checkpoint보다 한 단계 높은 안전 기록만 추가한다."""
    verified, existing_generation = load(
        ledger, anchor, secret, minimum_sequence=minimum_sequence,
        minimum_public_generation=minimum_public_generation,
    )
    if (type(sequence) is not int or sequence != verified["sequence"] + 1
            or type(last_public_generation) is not int
            or last_public_generation < existing_generation):
        raise RecoveryBlocked("checkpoint_non_monotonic_update")
    validate_events(events)
    validate_events(verified["events"] + events)
    previous = _read(_entry_path(ledger, verified["sequence"]))
    entry = _seal({
        "format": FORMAT, "sequence": sequence,
        "previous_sha256": _hash(previous),
        "last_public_generation": last_public_generation, "events": events,
    }, secret)
    _write_once(_entry_path(ledger, sequence), entry)
    start = _read(anchor / "head.json")["first_sequence"]
    _publish_anchor(anchor, _seal({
        "format": FORMAT, "first_sequence": start, "sequence": sequence,
        "last_public_generation": last_public_generation,
        "record_sha256": _hash(entry),
    }, secret))
