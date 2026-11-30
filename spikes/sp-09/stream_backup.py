"""SP-09 합성 백업용 제한 메모리 청크 AES-256-GCM 포맷.

각 청크와 종료 기록을 독립적으로 인증해 순서 변경·누락·뒷부분 잘림을
검출한다. 복호화 출력은 최종 종료 태그 검증 전까지 *미검증 스트림*이다.
호출자는 반드시 새 격리 복원 DB/임시 영역에만 기록하고 함수 성공 후
검증된 결과를 공개해야 한다. 기존 소형 sealed_backup 포맷과 별개이다.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import secrets
import struct
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from safety_manifest import HEX_DIGEST, RecoveryBlocked, stable_bytes
from sealed_backup import KEY_ID


MAGIC = b"CGSP09-STREAM\x00\x01"
ALGORITHM = "AES-256-GCM-CHUNKED"
VERSION = 1
DEFAULT_CHUNK = 1024 * 1024
MAX_CHUNK = 4 * 1024 * 1024
MAX_HEADER = 2048
MAX_FINAL = 512
MAX_INDEX = 0xFFFFFFFF
HEADER_FIELDS = {"format", "algorithm", "key_id", "chunk_bytes", "nonce_prefix", "label"}
FINAL_FIELDS = {"chunks", "plaintext_bytes", "plaintext_sha256"}


def _encode_size(number: int) -> bytes:
    return struct.pack(">I", number)


def _exact(reader: BinaryIO, count: int) -> bytes:
    parts: list[bytes] = []
    while count:
        part = reader.read(count)
        if not isinstance(part, bytes) or not part:
            raise RecoveryBlocked("stream_truncated")
        parts.append(part)
        count -= len(part)
    return b"".join(parts)


def _write(writer: BinaryIO, data: bytes) -> None:
    written = writer.write(data)
    if written is not None and written != len(data):
        raise RecoveryBlocked("stream_write_incomplete")


def _nonce(prefix: bytes, index: int) -> bytes:
    return prefix + _encode_size(index)


def _valid_key(key: bytes) -> None:
    if not isinstance(key, bytes) or len(key) != 32:
        raise RecoveryBlocked("stream_key_invalid")


def _valid_id(value: str) -> None:
    if not isinstance(value, str) or not KEY_ID.fullmatch(value):
        raise RecoveryBlocked("stream_key_id_invalid")


def _valid_label(label: str) -> None:
    if not isinstance(label, str) or not 1 <= len(label) <= 100:
        raise RecoveryBlocked("stream_label_invalid")
    if any(ord(char) < 32 or ord(char) > 126 for char in label):
        raise RecoveryBlocked("stream_label_invalid")


def encrypt_stream(
    reader: BinaryIO, writer: BinaryIO, *,
    key: bytes, key_id: str, label: str,
    chunk_bytes: int = DEFAULT_CHUNK,
) -> dict:
    """백업에 평문 중간 파일을 쓰지 않고 입력 스트림을 청크 암호화한다."""
    _valid_key(key)
    _valid_id(key_id)
    _valid_label(label)
    if type(chunk_bytes) is not int or not 1 <= chunk_bytes <= MAX_CHUNK:
        raise RecoveryBlocked("stream_chunk_size_invalid")
    prefix = secrets.token_bytes(8)
    header = {
        "format": VERSION, "algorithm": ALGORITHM, "key_id": key_id,
        "chunk_bytes": chunk_bytes,
        "nonce_prefix": base64.b64encode(prefix).decode("ascii"),
        "label": label,
    }
    header_bytes = stable_bytes(header)
    header_hash = hashlib.sha256(header_bytes).digest()
    _write(writer, MAGIC + _encode_size(len(header_bytes)) + header_bytes)
    encryptor = AESGCM(key)
    count, size = 0, 0
    digest = hashlib.sha256()
    while True:
        chunk = reader.read(chunk_bytes)
        if not isinstance(chunk, bytes):
            raise RecoveryBlocked("stream_input_invalid")
        if not chunk:
            break
        if len(chunk) > chunk_bytes or count >= MAX_INDEX:
            raise RecoveryBlocked("stream_input_invalid")
        cipher = encryptor.encrypt(
            _nonce(prefix, count), chunk,
            b"chunk" + header_hash + _encode_size(count),
        )
        _write(writer, _encode_size(len(cipher)))
        _write(writer, cipher)
        digest.update(chunk)
        size += len(chunk)
        count += 1
    summary = {
        "chunks": count, "plaintext_bytes": size,
        "plaintext_sha256": digest.hexdigest(),
    }
    final = encryptor.encrypt(
        _nonce(prefix, MAX_INDEX), stable_bytes(summary),
        b"final" + header_hash,
    )
    _write(writer, _encode_size(0) + _encode_size(len(final)) + final)
    return {**summary, "header_sha256": header_hash.hex(), "chunk_bytes": chunk_bytes}


def decrypt_stream(
    reader: BinaryIO, writer: BinaryIO, *,
    keyring: dict[str, bytes], expected_label: str,
    expected_header_sha256: str | None = None,
) -> dict:
    """완결 확인 전까지 writer 출력은 *절대 공개하지 않는* 격리 데이터."""
    _valid_label(expected_label)
    if not isinstance(keyring, dict):
        raise RecoveryBlocked("stream_key_unavailable")
    if _exact(reader, len(MAGIC)) != MAGIC:
        raise RecoveryBlocked("stream_format_unsupported")
    header_size = struct.unpack(">I", _exact(reader, 4))[0]
    if not 0 < header_size <= MAX_HEADER:
        raise RecoveryBlocked("stream_header_invalid")
    header_bytes = _exact(reader, header_size)
    try:
        header = json.loads(header_bytes)
    except (ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("stream_header_invalid") from None
    if not isinstance(header, dict) or set(header) != HEADER_FIELDS:
        raise RecoveryBlocked("stream_header_invalid")
    if (type(header["format"]) is not int or header["format"] != VERSION
            or header["algorithm"] != ALGORITHM):
        raise RecoveryBlocked("stream_format_unsupported")
    _valid_id(header["key_id"])
    _valid_label(header["label"])
    size_limit = header["chunk_bytes"]
    if type(size_limit) is not int or not 1 <= size_limit <= MAX_CHUNK:
        raise RecoveryBlocked("stream_header_invalid")
    try:
        prefix = base64.b64decode(header["nonce_prefix"], validate=True)
    except (ValueError, binascii.Error, TypeError):
        raise RecoveryBlocked("stream_header_invalid") from None
    if len(prefix) != 8:
        raise RecoveryBlocked("stream_header_invalid")
    header_hash = hashlib.sha256(header_bytes).digest()
    if header["label"] != expected_label:
        raise RecoveryBlocked("stream_identity_mismatch")
    if expected_header_sha256 is not None:
        if (not isinstance(expected_header_sha256, str)
                or not HEX_DIGEST.fullmatch(expected_header_sha256)
                or header_hash.hex() != expected_header_sha256):
            raise RecoveryBlocked("stream_untrusted_header")
    if header["key_id"] not in keyring:
        raise RecoveryBlocked("stream_key_unavailable")
    key = keyring[header["key_id"]]
    _valid_key(key)
    decryptor = AESGCM(key)
    count, byte_count = 0, 0
    digest = hashlib.sha256()
    while True:
        record_size = struct.unpack(">I", _exact(reader, 4))[0]
        if record_size == 0:
            break
        if not 16 <= record_size <= size_limit + 16 or count >= MAX_INDEX:
            raise RecoveryBlocked("stream_record_invalid")
        encrypted = _exact(reader, record_size)
        try:
            chunk = decryptor.decrypt(
                _nonce(prefix, count), encrypted,
                b"chunk" + header_hash + _encode_size(count),
            )
        except InvalidTag:
            raise RecoveryBlocked("stream_authentication_failed") from None
        if not chunk or len(chunk) > size_limit:
            raise RecoveryBlocked("stream_record_invalid")
        _write(writer, chunk)
        digest.update(chunk)
        byte_count += len(chunk)
        count += 1

    final_size = struct.unpack(">I", _exact(reader, 4))[0]
    if not 16 <= final_size <= MAX_FINAL:
        raise RecoveryBlocked("stream_final_invalid")
    try:
        final = decryptor.decrypt(
            _nonce(prefix, MAX_INDEX), _exact(reader, final_size),
            b"final" + header_hash,
        )
    except InvalidTag:
        raise RecoveryBlocked("stream_authentication_failed") from None
    try:
        summary = json.loads(final)
    except (ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("stream_final_invalid") from None
    if (not isinstance(summary, dict) or set(summary) != FINAL_FIELDS
            or type(summary["chunks"]) is not int
            or type(summary["plaintext_bytes"]) is not int
            or not isinstance(summary["plaintext_sha256"], str)
            or not HEX_DIGEST.fullmatch(summary["plaintext_sha256"])):
        raise RecoveryBlocked("stream_final_invalid")
    if (summary["chunks"] != count or summary["plaintext_bytes"] != byte_count
            or summary["plaintext_sha256"] != digest.hexdigest()):
        raise RecoveryBlocked("stream_final_mismatch")
    if reader.read(1):
        raise RecoveryBlocked("stream_trailing_bytes")
    return {**summary, "header_sha256": header_hash.hex(), "chunk_bytes": size_limit}
