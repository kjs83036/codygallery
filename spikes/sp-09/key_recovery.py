"""SP-09 합성 백업 데이터 키의 별도 복구 키 래핑·회전 계약.

AES-256-GCM으로 무작위 데이터 암호키(DEK)를 별도 복구 키(KEK)로 보호한다.
백업과 KEK를 같은 접근 권한으로 보관하지 않는 것은 호출자의 책임이다.
외부 KMS·키 금고·별도 장치 보존/운영 복구 기능이 아니라 소형 합성 검증이다.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from safety_manifest import HEX_DIGEST, RecoveryBlocked, stable_bytes


FORMAT = 1
ALGORITHM = "AES-256-GCM-KEY-WRAP"
KEY_ID = re.compile(r"[A-Za-z0-9_-]{1,48}\Z")
DOCUMENT_KEYS = {
    "format", "algorithm", "data_key_id", "recovery_key_id",
    "backup_sha256", "nonce", "wrapped_key",
}


def _valid_key(key: bytes) -> None:
    if not isinstance(key, bytes) or len(key) != 32:
        raise RecoveryBlocked("recovery_key_invalid")


def _valid_id(value: str) -> None:
    if not isinstance(value, str) or not KEY_ID.fullmatch(value):
        raise RecoveryBlocked("recovery_key_id_invalid")


def _decode(value: object) -> bytes:
    if not isinstance(value, str):
        raise RecoveryBlocked("recovery_key_document_invalid")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise RecoveryBlocked("recovery_key_document_invalid") from None


def _aad(document: dict) -> bytes:
    return stable_bytes({
        name: document[name] for name in (
            "format", "algorithm", "data_key_id", "recovery_key_id", "backup_sha256",
        )
    })


def wrap_data_key(data_key: bytes, *, data_key_id: str,
                  backup_sha256: str, recovery_key: bytes,
                  recovery_key_id: str) -> bytes:
    """암호화 백업의 SHA-256과 데이터 키 ID를 묶어서 DEK만 암호화한다."""
    _valid_key(data_key)
    _valid_key(recovery_key)
    _valid_id(data_key_id)
    _valid_id(recovery_key_id)
    if not isinstance(backup_sha256, str) or not HEX_DIGEST.fullmatch(backup_sha256):
        raise RecoveryBlocked("recovery_backup_digest_invalid")
    document = {
        "format": FORMAT, "algorithm": ALGORITHM, "data_key_id": data_key_id,
        "recovery_key_id": recovery_key_id, "backup_sha256": backup_sha256,
    }
    nonce = secrets.token_bytes(12)
    wrapped = AESGCM(recovery_key).encrypt(nonce, data_key, _aad(document))
    return stable_bytes({
        **document,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "wrapped_key": base64.b64encode(wrapped).decode("ascii"),
    })


def unwrap_data_key(document_bytes: bytes, *, recovery_keys: dict[str, bytes],
                    expected_data_key_id: str, expected_backup_sha256: str) -> bytes:
    """복원자가 이미 아는 백업 SHA·데이터 키 ID와 일치할 때만 복구."""
    _valid_id(expected_data_key_id)
    if (not isinstance(expected_backup_sha256, str)
            or not HEX_DIGEST.fullmatch(expected_backup_sha256)):
        raise RecoveryBlocked("recovery_backup_digest_invalid")
    if not isinstance(document_bytes, bytes) or not 0 < len(document_bytes) <= 4096:
        raise RecoveryBlocked("recovery_key_document_invalid")
    try:
        document = json.loads(document_bytes)
    except (ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("recovery_key_document_invalid") from None
    if not isinstance(document, dict) or set(document) != DOCUMENT_KEYS:
        raise RecoveryBlocked("recovery_key_document_invalid")
    if (type(document["format"]) is not int or document["format"] != FORMAT
            or document["algorithm"] != ALGORITHM):
        raise RecoveryBlocked("recovery_key_format_unsupported")
    data_id = document["data_key_id"]
    recovery_id = document["recovery_key_id"]
    digest = document["backup_sha256"]
    if (not isinstance(data_id, str) or not KEY_ID.fullmatch(data_id)
            or not isinstance(recovery_id, str) or not KEY_ID.fullmatch(recovery_id)
            or not isinstance(digest, str) or not HEX_DIGEST.fullmatch(digest)):
        raise RecoveryBlocked("recovery_key_document_invalid")
    if (data_id != expected_data_key_id
            or not hmac.compare_digest(digest, expected_backup_sha256)):
        raise RecoveryBlocked("recovery_key_binding_mismatch")
    if not isinstance(recovery_keys, dict) or recovery_id not in recovery_keys:
        raise RecoveryBlocked("recovery_key_unavailable")
    recovery_key = recovery_keys[recovery_id]
    _valid_key(recovery_key)
    nonce = _decode(document["nonce"])
    wrapped = _decode(document["wrapped_key"])
    if len(nonce) != 12 or len(wrapped) != 48:
        raise RecoveryBlocked("recovery_key_document_invalid")
    try:
        data_key = AESGCM(recovery_key).decrypt(nonce, wrapped, _aad(document))
    except InvalidTag:
        raise RecoveryBlocked("recovery_key_authentication_failed") from None
    _valid_key(data_key)
    return data_key


def rewrap_data_key(document_bytes: bytes, *, old_recovery_keys: dict[str, bytes],
                    new_recovery_key: bytes, new_recovery_key_id: str,
                    expected_data_key_id: str,
                    expected_backup_sha256: str) -> bytes:
    """기존 KEK가 아직 있는 상태에서만 복구 키 래핑을 새 KEK로 교체한다."""
    old = unwrap_data_key(
        document_bytes, recovery_keys=old_recovery_keys,
        expected_data_key_id=expected_data_key_id,
        expected_backup_sha256=expected_backup_sha256,
    )
    _valid_id(new_recovery_key_id)
    old_id = json.loads(document_bytes)["recovery_key_id"]
    if old_id == new_recovery_key_id:
        raise RecoveryBlocked("recovery_key_rotation_id_reused")
    return wrap_data_key(
        old, data_key_id=expected_data_key_id,
        backup_sha256=expected_backup_sha256,
        recovery_key=new_recovery_key,
        recovery_key_id=new_recovery_key_id,
    )
