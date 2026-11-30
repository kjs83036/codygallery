"""별도 KEK를 이용한 백업 DEK 복구·회전·변조 차단 회귀."""

import base64
import json
from pathlib import Path
import secrets
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from key_recovery import rewrap_data_key, unwrap_data_key, wrap_data_key
from safety_manifest import RecoveryBlocked, create_manifest, sha256, stable_bytes
from sealed_backup import open_sealed, seal


DEK = bytes(range(32))
KEK1 = bytes(range(32, 64))
KEK2 = bytes(range(64, 96))
BACKUP_HASH = sha256(b"owned-backup-ciphertext")
DATA_ID = "synthetic-data-v1"
KEK_ID = "synthetic-recovery-v1"


def wrapped():
    return wrap_data_key(
        DEK, data_key_id=DATA_ID, backup_sha256=BACKUP_HASH,
        recovery_key=KEK1, recovery_key_id=KEK_ID,
    )


def unwrap(value, *, keys=None, data_id=DATA_ID, digest=BACKUP_HASH):
    return unwrap_data_key(
        value, recovery_keys={KEK_ID: KEK1} if keys is None else keys,
        expected_data_key_id=data_id, expected_backup_sha256=digest,
    )


def test_wrapped_dek_restores_without_exposing_plaintext():
    document = wrapped()
    assert DEK not in document and KEK1 not in document
    assert unwrap(document) == DEK
    assert wrap_data_key(
        DEK, data_key_id=DATA_ID, backup_sha256=BACKUP_HASH,
        recovery_key=KEK1, recovery_key_id=KEK_ID,
    ) != document


def test_rewrap_recovery_key_retains_backup_dek():
    old = wrapped()
    rotated = rewrap_data_key(
        old, old_recovery_keys={KEK_ID: KEK1},
        new_recovery_key=KEK2, new_recovery_key_id="synthetic-recovery-v2",
        expected_data_key_id=DATA_ID, expected_backup_sha256=BACKUP_HASH,
    )
    assert unwrap(rotated, keys={"synthetic-recovery-v2": KEK2}) == DEK
    with pytest.raises(RecoveryBlocked, match="recovery_key_unavailable"):
        unwrap(rotated, keys={KEK_ID: KEK1})
    # 이전 래핑을 폐기하기 전에 이전 KEK가 사라지면 회전 자체가 불가능하다.
    with pytest.raises(RecoveryBlocked, match="recovery_key_unavailable"):
        rewrap_data_key(
            old, old_recovery_keys={}, new_recovery_key=KEK2,
            new_recovery_key_id="synthetic-recovery-v2",
            expected_data_key_id=DATA_ID,
            expected_backup_sha256=BACKUP_HASH,
        )


def test_recovery_key_rotation_requires_new_key_id():
    with pytest.raises(RecoveryBlocked, match="recovery_key_rotation_id_reused"):
        rewrap_data_key(
            wrapped(), old_recovery_keys={KEK_ID: KEK1},
            new_recovery_key=KEK2, new_recovery_key_id=KEK_ID,
            expected_data_key_id=DATA_ID,
            expected_backup_sha256=BACKUP_HASH,
        )


@pytest.mark.parametrize("case,expected", [
    ("missing_key", "recovery_key_unavailable"),
    ("wrong_key", "recovery_key_authentication_failed"),
    ("metadata_data_id", "recovery_key_binding_mismatch"),
    ("metadata_digest", "recovery_key_binding_mismatch"),
    ("recovery_id", "recovery_key_unavailable"),
    ("nonce", "recovery_key_authentication_failed"),
    ("ciphertext", "recovery_key_authentication_failed"),
    ("missing_field", "recovery_key_document_invalid"),
    ("extra_field", "recovery_key_document_invalid"),
    ("truncated_ciphertext", "recovery_key_document_invalid"),
    ("unknown_version", "recovery_key_format_unsupported"),
    ("invalid_json", "recovery_key_document_invalid"),
    ("bad_base64", "recovery_key_document_invalid"),
    ("oversized", "recovery_key_document_invalid"),
])
def test_untrusted_recovery_document_rejected(case, expected):
    document = json.loads(wrapped())
    payload = None
    keys = {KEK_ID: KEK1}
    if case == "missing_key":
        keys = {}
    elif case == "wrong_key":
        keys = {KEK_ID: KEK2}
    elif case == "metadata_data_id":
        document["data_key_id"] = "synthetic-data-v2"
    elif case == "metadata_digest":
        document["backup_sha256"] = "f" * 64
    elif case == "recovery_id":
        document["recovery_key_id"] = "other-recovery"
    elif case in ("nonce", "ciphertext"):
        name = "nonce" if case == "nonce" else "wrapped_key"
        changed = bytearray(base64.b64decode(document[name]))
        changed[0] ^= 1
        document[name] = base64.b64encode(changed).decode("ascii")
    elif case == "missing_field":
        document.pop("backup_sha256")
    elif case == "extra_field":
        document["unexpected"] = 1
    elif case == "truncated_ciphertext":
        document["wrapped_key"] = base64.b64encode(bytes(12)).decode("ascii")
    elif case == "unknown_version":
        document["format"] = 2
    elif case == "invalid_json":
        payload = b"not-json"
    elif case == "bad_base64":
        document["nonce"] = "*"
    elif case == "oversized":
        payload = b"x" * 4097
    if payload is None:
        payload = stable_bytes(document)
    with pytest.raises(RecoveryBlocked, match=expected):
        unwrap(payload, keys=keys)


@pytest.mark.parametrize("data_id,backup_hash,key,expected", [
    ("../unsafe", BACKUP_HASH, KEK1, "recovery_key_id_invalid"),
    (DATA_ID, "bad-hash", KEK1, "recovery_backup_digest_invalid"),
    (DATA_ID, BACKUP_HASH, b"short", "recovery_key_invalid"),
    ("", BACKUP_HASH, KEK1, "recovery_key_id_invalid"),
])
def test_untrusted_wrapping_inputs_rejected(data_id, backup_hash, key, expected):
    with pytest.raises(RecoveryBlocked, match=expected):
        wrap_data_key(DEK, data_key_id=data_id, backup_sha256=backup_hash,
                      recovery_key=key, recovery_key_id=KEK_ID)


def test_external_backup_digest_prevents_cross_archive_key_swap():
    with pytest.raises(RecoveryBlocked, match="recovery_key_binding_mismatch"):
        unwrap(wrapped(), digest=sha256(b"different-archive"))
    with pytest.raises(RecoveryBlocked, match="recovery_key_binding_mismatch"):
        unwrap(wrapped(), data_id="synthetic-data-v2")


def test_new_python_process_restores_encrypted_synthetic_backup(tmp_path):
    """복구 시작 프로세스는 DEK를 보유하지 않고 KEK만 표준입력으로 받는다."""
    images = {"img1.bin": b"synthetic-confidential-image"}
    rows = [{
        "id": 1, "owner_id": 1, "state": "visible",
        "url_digest": sha256(b"https://synthetic.invalid/item"),
        "image": "img1.bin", "image_sha256": sha256(images["img1.bin"]),
    }]
    dump = b"synthetic-pg-archive-from-previous-process"
    manifest = create_manifest(dump, rows, images, 100)
    data_key = secrets.token_bytes(32)
    recovery_key = secrets.token_bytes(32)
    archive = seal(manifest, dump, rows, images,
                   key_id=DATA_ID, key=data_key)
    digest = sha256(archive)
    wrapped_key = wrap_data_key(
        data_key, data_key_id=DATA_ID, backup_sha256=digest,
        recovery_key=recovery_key, recovery_key_id=KEK_ID,
    )
    archive_path = tmp_path / "encrypted-backup.aead"
    wrapped_path = tmp_path / "wrapped-dek.json"
    archive_path.write_bytes(archive)
    wrapped_path.write_bytes(wrapped_key)

    source_dir = str(Path(__file__).resolve().parents[1])
    script = (
        "import json,sys;from pathlib import Path;"
        "sys.path.insert(0,sys.argv[1]);"
        "from key_recovery import unwrap_data_key;"
        "from sealed_backup import open_sealed;"
        "from safety_manifest import sha256;"
        "archive=Path(sys.argv[2]).read_bytes();"
        "wrapped=Path(sys.argv[3]).read_bytes();"
        "key=unwrap_data_key(wrapped,recovery_keys={sys.argv[4]:sys.stdin.buffer.read()},"
        "expected_data_key_id=sys.argv[5],expected_backup_sha256=sha256(archive));"
        "manifest,dump,images=open_sealed(archive,{sys.argv[5]:key});"
        "print(json.dumps({'generation':manifest['generation'],"
        "'image_count':len(images),'dump_matches':sha256(dump)==manifest['db']['sha256']}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, source_dir,
         str(archive_path), str(wrapped_path), KEK_ID, DATA_ID],
        input=recovery_key, capture_output=True, timeout=15, check=True,
    )
    assert json.loads(result.stdout) == {
        "generation": 100, "image_count": 1, "dump_matches": True,
    }
    assert recovery_key not in result.stdout and data_key not in result.stdout


def test_external_process_without_recovery_key_cannot_restore(tmp_path):
    key_file = tmp_path / "wrapped.json"
    key_file.write_bytes(wrapped())
    with pytest.raises(RecoveryBlocked, match="recovery_key_unavailable"):
        unwrap_data_key(
            key_file.read_bytes(), recovery_keys={},
            expected_data_key_id=DATA_ID,
            expected_backup_sha256=BACKUP_HASH,
        )
