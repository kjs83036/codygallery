"""SP-09 일회용 합성 백업의 인증된 암호화(AES-256-GCM) 계약.

암호키는 호출자가 외부에서 제공하고, 암호문·원장·Git에 기록하지 않는다.
합성 소용량 바이트만 메모리에서 암호화한다. 대용량 운영 백업용 스트리밍
암호화·KMS/키 회전 정책·영구 저장소 ACL은 아직 제공하지 않는다.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from safety_manifest import (
    HEX_DIGEST, IMAGE_NAME, RecoveryBlocked, sha256, stable_bytes,
    verify_manifest,
)


FORMAT = 1
ALGORITHM = "AES-256-GCM"
KEY_ID = re.compile(r"[a-zA-Z0-9_-]{1,48}\Z")
NONCE_BYTES = 12
MAX_PAYLOAD = 16 * 1024 * 1024
MAX_SEALED = 24 * 1024 * 1024
ENVELOPE_KEYS = {
    "format", "algorithm", "key_id", "manifest_sha256", "nonce", "ciphertext",
}


def _key(key: bytes) -> None:
    if not isinstance(key, bytes) or len(key) != 32:
        raise RecoveryBlocked("encryption_key_invalid")


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _decode(value: object) -> bytes:
    if not isinstance(value, str):
        raise RecoveryBlocked("sealed_payload_invalid")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise RecoveryBlocked("sealed_payload_invalid") from None


def _aad(envelope: dict) -> bytes:
    return stable_bytes({
        key: envelope[key]
        for key in ("format", "algorithm", "key_id", "manifest_sha256")
    })


def seal(manifest: dict, dump: bytes, rows: list[dict],
         images: dict[str, bytes], *, key_id: str, key: bytes) -> bytes:
    """서명되지 않은 백업 파일 묶음을 인증된 하나의 암호문으로 게시 전 인코딩."""
    _key(key)
    if not isinstance(key_id, str) or not KEY_ID.fullmatch(key_id):
        raise RecoveryBlocked("encryption_key_id_invalid")
    verify_manifest(manifest, dump, rows, images)
    payload = stable_bytes({
        "manifest": manifest, "dump": _encode(dump),
        "images": {name: _encode(data) for name, data in sorted(images.items())},
    })
    if len(payload) > MAX_PAYLOAD:
        raise RecoveryBlocked("sealed_payload_too_large")
    envelope = {
        "format": FORMAT, "algorithm": ALGORITHM, "key_id": key_id,
        "manifest_sha256": sha256(stable_bytes(manifest)),
    }
    nonce = secrets.token_bytes(NONCE_BYTES)
    encrypted = AESGCM(key).encrypt(nonce, payload, _aad(envelope))
    result = stable_bytes({
        **envelope, "nonce": _encode(nonce), "ciphertext": _encode(encrypted),
    })
    if len(result) > MAX_SEALED:
        raise RecoveryBlocked("sealed_payload_too_large")
    return result


def open_sealed(blob: bytes, keyring: dict[str, bytes], *,
                expected_manifest_sha256: str | None = None
                ) -> tuple[dict, bytes, dict[str, bytes]]:
    """복원 전 AEAD 태그를 확인한다. DB 행 결속은 실제 pg_restore 이후 검사."""
    if not isinstance(blob, bytes) or not blob or len(blob) > MAX_SEALED:
        raise RecoveryBlocked("sealed_envelope_invalid")
    try:
        envelope = json.loads(blob)
    except (ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("sealed_envelope_invalid") from None
    if not isinstance(envelope, dict) or set(envelope) != ENVELOPE_KEYS:
        raise RecoveryBlocked("sealed_envelope_invalid")
    if (type(envelope["format"]) is not int or envelope["format"] != FORMAT
            or envelope["algorithm"] != ALGORITHM):
        raise RecoveryBlocked("sealed_format_unsupported")
    key_id = envelope["key_id"]
    digest = envelope["manifest_sha256"]
    if (not isinstance(key_id, str) or not KEY_ID.fullmatch(key_id)
            or not isinstance(digest, str) or not HEX_DIGEST.fullmatch(digest)):
        raise RecoveryBlocked("sealed_metadata_invalid")
    if (expected_manifest_sha256 is not None
            and (not isinstance(expected_manifest_sha256, str)
                 or not HEX_DIGEST.fullmatch(expected_manifest_sha256)
                 or expected_manifest_sha256 != digest)):
        raise RecoveryBlocked("sealed_manifest_not_trusted")
    if not isinstance(keyring, dict) or key_id not in keyring:
        raise RecoveryBlocked("encryption_key_unavailable")
    key = keyring[key_id]
    _key(key)
    nonce = _decode(envelope["nonce"])
    ciphertext = _decode(envelope["ciphertext"])
    if len(nonce) != NONCE_BYTES or len(ciphertext) < 16:
        raise RecoveryBlocked("sealed_envelope_invalid")
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, _aad(envelope))
    except InvalidTag:
        raise RecoveryBlocked("sealed_authentication_failed") from None
    if len(plaintext) > MAX_PAYLOAD:
        raise RecoveryBlocked("sealed_payload_too_large")
    try:
        payload = json.loads(plaintext)
    except (ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("sealed_payload_invalid") from None
    if not isinstance(payload, dict) or set(payload) != {"manifest", "dump", "images"}:
        raise RecoveryBlocked("sealed_payload_invalid")
    manifest, entries = payload["manifest"], payload["images"]
    if (not isinstance(manifest, dict) or not isinstance(entries, dict)
            or any(not isinstance(name, str) or not IMAGE_NAME.fullmatch(name)
                   for name in entries)):
        raise RecoveryBlocked("sealed_payload_invalid")
    if sha256(stable_bytes(manifest)) != digest:
        raise RecoveryBlocked("sealed_manifest_mismatch")
    dump = _decode(payload["dump"])
    images = {name: _decode(value) for name, value in entries.items()}
    return manifest, dump, images
