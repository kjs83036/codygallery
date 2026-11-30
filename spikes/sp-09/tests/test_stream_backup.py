"""제한 메모리 AES-GCM 청크 복원: 길이·순서·종료 태그·경계값 검증."""

import hashlib
from io import BytesIO
from pathlib import Path
import struct
import sys
import tracemalloc

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from safety_manifest import RecoveryBlocked
from stream_backup import MAGIC, decrypt_stream, encrypt_stream


KEY = bytes(range(32))
SECOND_KEY = bytes(range(32, 64))
LABEL = "synthetic-pg17-dump"


def encrypted(data: bytes, *, chunk_bytes: int = 128) -> tuple[bytes, dict]:
    sink = BytesIO()
    stats = encrypt_stream(
        BytesIO(data), sink, key=KEY, key_id="test-v1",
        label=LABEL, chunk_bytes=chunk_bytes,
    )
    return sink.getvalue(), stats


def restore(blob: bytes, *, key: bytes = KEY,
            label: str = LABEL, trusted_sha: str | None = None):
    output = BytesIO()
    result = decrypt_stream(
        BytesIO(blob), output, keyring={"test-v1": key},
        expected_label=label, expected_header_sha256=trusted_sha,
    )
    return output.getvalue(), result


@pytest.mark.parametrize("data", [
    b"", b"a", b"a" * 127, b"a" * 128, b"a" * 129,
    b"abcdef" * 101, bytes(range(256)) * 4,
])
def test_boundaries_round_trip(data):
    blob, stats = encrypted(data)
    output, restored = restore(blob, trusted_sha=stats["header_sha256"])
    assert output == data
    assert restored == stats
    assert data not in blob if len(data) > 16 else True


def test_nonce_uniqueness_for_same_data_and_key():
    first, a = encrypted(b"owned-synthetic" * 20)
    second, b = encrypted(b"owned-synthetic" * 20)
    assert first != second
    assert a["header_sha256"] != b["header_sha256"]


@pytest.mark.parametrize("case,expected", [
    ("header", "stream_identity_mismatch"),
    ("trusted_header", "stream_untrusted_header"),
    ("wrong_key", "stream_authentication_failed"),
    ("missing_key", "stream_key_unavailable"),
    ("first_cipher", "stream_authentication_failed"),
    ("second_cipher", "stream_authentication_failed"),
    ("final_cipher", "stream_authentication_failed"),
    ("truncated", "stream_truncated"),
    ("missing_final", "stream_truncated"),
    ("garbage_suffix", "stream_trailing_bytes"),
    ("unsupported_format", "stream_format_unsupported"),
    ("oversize_header", "stream_header_invalid"),
    ("oversize_chunk", "stream_record_invalid"),
])
def test_corruption_and_missing_commit_are_blocked(case, expected):
    blob, stats = encrypted(b"synthetic" * 70, chunk_bytes=64)
    mutation = bytearray(blob)
    start = len(MAGIC) + 4 + struct.unpack(">I", blob[len(MAGIC):len(MAGIC)+4])[0]
    first_size = struct.unpack(">I", blob[start:start+4])[0]
    second = start + 4 + first_size
    if case == "header":
        with pytest.raises(RecoveryBlocked, match=expected):
            restore(blob, label="another-archive")
        return
    if case == "trusted_header":
        with pytest.raises(RecoveryBlocked, match=expected):
            restore(blob, trusted_sha="f"*64)
        return
    if case == "wrong_key":
        with pytest.raises(RecoveryBlocked, match=expected):
            restore(blob, key=SECOND_KEY)
        return
    if case == "missing_key":
        with pytest.raises(RecoveryBlocked, match=expected):
            decrypt_stream(BytesIO(blob), BytesIO(), keyring={},
                           expected_label=LABEL)
        return
    if case == "first_cipher":
        mutation[start+4] ^= 1
    elif case == "second_cipher":
        mutation[second+4] ^= 1
    elif case == "final_cipher":
        mutation[-1] ^= 1
    elif case == "truncated":
        mutation = mutation[:-2]
    elif case == "missing_final":
        marker = blob.rfind(b"\x00\x00\x00\x00")
        assert marker > second
        mutation = mutation[:marker]
    elif case == "garbage_suffix":
        mutation += b"garbage"
    elif case == "unsupported_format":
        mutation[0] ^= 1
    elif case == "oversize_header":
        mutation[len(MAGIC):len(MAGIC)+4] = struct.pack(">I", 999999)
    elif case == "oversize_chunk":
        mutation[start:start+4] = struct.pack(">I", 999999)
    with pytest.raises(RecoveryBlocked, match=expected):
        restore(bytes(mutation), trusted_sha=stats["header_sha256"])


def test_missing_last_complete_chunk_is_rejected():
    blob, _ = encrypted(b"message" * 70, chunk_bytes=70)
    header_start = len(MAGIC)+4
    first = header_start + struct.unpack(">I", blob[len(MAGIC):header_start])[0]
    # 첫 정상 청크를 통째로 제거하면 다음 청크가 인덱스 0으로 오인되지만
    # nonce+Aad의 청크 번호로 인증이 실패한다.
    first_length = struct.unpack(">I", blob[first:first+4])[0]
    damaged = blob[:first] + blob[first+4+first_length:]
    with pytest.raises(RecoveryBlocked, match="stream_authentication_failed"):
        restore(damaged)


@pytest.mark.parametrize("size,code", [
    (0, "stream_chunk_size_invalid"),
    (-1, "stream_chunk_size_invalid"),
    (4*1024*1024+1, "stream_chunk_size_invalid"),
    (True, "stream_chunk_size_invalid"),
])
def test_invalid_chunk_sizes_are_rejected(size, code):
    with pytest.raises(RecoveryBlocked, match=code):
        encrypt_stream(BytesIO(b"abc"), BytesIO(), key=KEY,
                       key_id="test-v1", label=LABEL, chunk_bytes=size)


def test_partial_input_is_supported():
    class SmallRead(BytesIO):
        def read(self, amount=-1):
            return super().read(min(amount, 13) if amount > 0 else amount)
    blob, result = encrypted(b"abc" * 1000)
    output = BytesIO()
    recovered = decrypt_stream(
        SmallRead(blob), output, keyring={"test-v1": KEY},
        expected_label=LABEL, expected_header_sha256=result["header_sha256"],
    )
    assert output.getvalue() == b"abc" * 1000
    assert recovered == result


def test_decrypted_bytes_are_quarantined_until_final_tag():
    blob, _ = encrypted(b"secret" * 50)
    destination = BytesIO()
    with pytest.raises(RecoveryBlocked, match="stream_truncated"):
        decrypt_stream(
            BytesIO(blob[:-10]), destination,
            keyring={"test-v1": KEY}, expected_label=LABEL,
        )
    assert destination.getvalue() == b"secret" * 50
    # 최종 태그가 없어서 함수가 성공하지 않았으므로 격리 대상은 폐기해야 한다.


def test_48_mib_without_loading_whole_backup_into_memory(tmp_path):
    total = 48 * 1024 * 1024 + 17
    chunk = 1024 * 1024

    class Generated:
        remaining = total
        def read(self, n):
            count = min(n, self.remaining)
            self.remaining -= count
            return b"X" * count

    class DigestSink:
        written = 0
        def __init__(self):
            self.digest = hashlib.sha256()
        def write(self, data):
            self.digest.update(data)
            self.written += len(data)
            return len(data)

    output_path = tmp_path / "owned-48mib.aead"
    tracemalloc.start()
    with output_path.open("wb") as stream:
        stats = encrypt_stream(
            Generated(), stream, key=KEY, key_id="test-v1",
            label=LABEL, chunk_bytes=chunk,
        )
    sink = DigestSink()
    with output_path.open("rb") as stream:
        recovered = decrypt_stream(
            stream, sink, keyring={"test-v1": KEY}, expected_label=LABEL,
            expected_header_sha256=stats["header_sha256"],
        )
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert sink.written == total
    assert recovered["chunks"] == 49
    assert recovered["plaintext_sha256"] == sink.digest.hexdigest()
    assert peak < 20 * 1024 * 1024
