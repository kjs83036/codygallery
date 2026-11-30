"""AES-GCM 합성 백업 기밀성·변조·키 교체와 복구 시 안전 중단 테스트."""

import base64
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safety_manifest import RecoveryBlocked, create_manifest, sha256, stable_bytes, verify_manifest
from sealed_backup import open_sealed, seal


IMAGES = {"img1.bin": b"owned-synthetic-sensitive-image-data"}
ROWS = [{
    "id": 1, "owner_id": 1, "state": "visible", "image": "img1.bin",
    "url_digest": sha256(b"https://synthetic.invalid/owned"),
    "image_sha256": sha256(IMAGES["img1.bin"]),
}]
DUMP = b"custom-format-pg-dump-synthetic-secret-database-bytes"
KEY1 = bytes(range(32))
KEY2 = bytes(range(32, 64))


def bundle(key=KEY1, key_id="test-version-1"):
    manifest = create_manifest(DUMP, ROWS, IMAGES, 100)
    return manifest, seal(manifest, DUMP, ROWS, IMAGES, key_id=key_id, key=key)


def test_sealed_roundtrip_and_plaintext_not_visible():
    manifest, ciphertext = bundle()
    assert DUMP not in ciphertext
    assert IMAGES["img1.bin"] not in ciphertext
    assert b"image_sha256" not in ciphertext
    recovered, dump, images = open_sealed(ciphertext, {"test-version-1": KEY1})
    assert recovered == manifest
    verify_manifest(recovered, dump, ROWS, images)


def test_same_key_uses_fresh_random_nonce():
    _, first = bundle()
    _, second = bundle()
    assert first != second
    assert json.loads(first)["nonce"] != json.loads(second)["nonce"]


def test_recover_older_backup_only_while_old_key_retained():
    _, earlier = bundle()
    _, later = bundle(key=KEY2, key_id="test-version-2")
    ring = {"test-version-1": KEY1, "test-version-2": KEY2}
    assert open_sealed(earlier, ring)[1] == DUMP
    assert open_sealed(later, ring)[1] == DUMP
    ring.pop("test-version-1")
    with pytest.raises(RecoveryBlocked, match="encryption_key_unavailable"):
        open_sealed(earlier, ring)
    assert open_sealed(later, ring)[1] == DUMP


@pytest.mark.parametrize("case,code", [
    ("wrong_key", "sealed_authentication_failed"),
    ("missing_key", "encryption_key_unavailable"),
    ("altered_ciphertext", "sealed_authentication_failed"),
    ("altered_nonce", "sealed_authentication_failed"),
    ("altered_digest", "sealed_authentication_failed"),
    ("altered_key_id", "sealed_authentication_failed"),
    ("extra_field", "sealed_envelope_invalid"),
    ("unsupported_format", "sealed_format_unsupported"),
    ("incomplete", "sealed_envelope_invalid"),
    ("corrupt_json", "sealed_envelope_invalid"),
    ("tampered_base64", "sealed_payload_invalid"),
])
def test_untrusted_ciphertext_fails_closed(case, code):
    _, blob = bundle()
    content = json.loads(blob)
    keyring = {"test-version-1": KEY1, "test-version-2": KEY1}
    if case == "wrong_key":
        keyring["test-version-1"] = KEY2
    elif case == "missing_key":
        keyring = {"test-version-2": KEY2}
    elif case == "altered_ciphertext":
        value = bytearray(base64.b64decode(content["ciphertext"]))
        value[5] ^= 1
        content["ciphertext"] = base64.b64encode(value).decode()
    elif case == "altered_nonce":
        value = bytearray(base64.b64decode(content["nonce"]))
        value[0] ^= 1
        content["nonce"] = base64.b64encode(value).decode()
    elif case == "altered_digest":
        content["manifest_sha256"] = "0" * 64
    elif case == "altered_key_id":
        content["key_id"] = "test-version-2"
    elif case == "extra_field":
        content["untrusted"] = "change"
    elif case == "unsupported_format":
        content["format"] = 2
    elif case == "incomplete":
        content.pop("ciphertext")
    elif case == "corrupt_json":
        blob = b"not valid json"
    elif case == "tampered_base64":
        content["ciphertext"] = "*not-base64*"
    if case != "corrupt_json":
        blob = stable_bytes(content)
    with pytest.raises(RecoveryBlocked, match=code):
        open_sealed(blob, keyring)


def test_trusted_manifest_digest_blocks_old_authenticated_bundle():
    manifest, blob = bundle()
    assert open_sealed(
        blob, {"test-version-1": KEY1},
        expected_manifest_sha256=sha256(stable_bytes(manifest)),
    )[1] == DUMP
    with pytest.raises(RecoveryBlocked, match="sealed_manifest_not_trusted"):
        open_sealed(blob, {"test-version-1": KEY1},
                    expected_manifest_sha256="f" * 64)


@pytest.mark.parametrize("key,key_id,code", [
    (b"short", "key-v1", "encryption_key_invalid"),
    (KEY1, "../bad", "encryption_key_id_invalid"),
    (KEY1, "has space", "encryption_key_id_invalid"),
    (KEY1, "", "encryption_key_id_invalid"),
])
def test_invalid_encryption_inputs_rejected(key, key_id, code):
    manifest = create_manifest(DUMP, ROWS, IMAGES, 100)
    with pytest.raises(RecoveryBlocked, match=code):
        seal(manifest, DUMP, ROWS, IMAGES, key_id=key_id, key=key)


def test_tampered_source_images_prevent_encrypting_wrong_version():
    manifest = create_manifest(DUMP, ROWS, IMAGES, 100)
    changed = {"img1.bin": b"latest-images-not-in-old-snapshot"}
    with pytest.raises(RecoveryBlocked, match="image_checksum_mismatch"):
        seal(manifest, DUMP, ROWS, changed, key_id="key-v1", key=KEY1)


def test_restore_row_binding_cannot_be_skipped_after_decryption():
    _, blob = bundle()
    manifest, dump, images = open_sealed(blob, {"test-version-1": KEY1})
    unsafe_rows = [{**ROWS[0], "image_sha256": "f" * 64}]
    with pytest.raises(RecoveryBlocked, match="backup_rows_mismatch"):
        verify_manifest(manifest, dump, unsafe_rows, images)
