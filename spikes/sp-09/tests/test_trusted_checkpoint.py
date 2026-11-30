"""분리된 로컬 안전 체크포인트와 연속 서명 원장의 무결성·복구 차단 테스트."""

from pathlib import Path
import json
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safety_manifest import RecoveryBlocked, sha256, stable_bytes
from trusted_checkpoint import append, bootstrap, load


SECRET = b"synthetic-hmac-key-not-used-in-production"
FIRST = [{"kind": "hide_work", "work_id": 2}]
SECOND = [{"kind": "block_url", "url_digest": sha256(b"https://example.invalid/unsafe")}]


def setup(tmp_path):
    ledger = tmp_path / "ledger"
    anchor = tmp_path / "anchor"
    ledger.mkdir()
    anchor.mkdir()
    bootstrap(ledger, anchor, SECRET, FIRST, 104, 103)
    return ledger, anchor


def verify(ledger, anchor, floor=104, generation=103, secret=SECRET):
    return load(ledger, anchor, secret,
                minimum_sequence=floor,
                minimum_public_generation=generation)


def test_signed_checkpoint_survives_new_reader_and_progresses(tmp_path):
    ledger, anchor = setup(tmp_path)
    record, gen = verify(ledger, anchor)
    assert record["sequence"] == 104 and record["events"] == FIRST
    assert gen == 103
    append(ledger, anchor, SECRET, events=SECOND, sequence=105,
           last_public_generation=106, minimum_sequence=104,
           minimum_public_generation=103)
    record, gen = verify(ledger, anchor, floor=105, generation=106)
    assert record["events"] == FIRST + SECOND
    assert record["sequence"] == 105 and gen == 106
    assert sorted(path.name for path in ledger.iterdir()) == [
        "safety-000000000104.json", "safety-000000000105.json"
    ]


def test_external_process_reads_signed_checkpoint_without_exporting_key(tmp_path):
    ledger, anchor = setup(tmp_path)
    append(ledger, anchor, SECRET, events=SECOND, sequence=105,
           last_public_generation=106, minimum_sequence=104,
           minimum_public_generation=103)
    helper = (
        "import sys,json;from pathlib import Path;"
        "sys.path.insert(0,sys.argv[1]);"
        "from trusted_checkpoint import load;"
        "record,generation=load(Path(sys.argv[2]),Path(sys.argv[3]),"
        "sys.stdin.buffer.read(),minimum_sequence=105,"
        "minimum_public_generation=106);"
        "print(json.dumps({'sequence':record['sequence'],"
        "'generation':generation,'events':len(record['events'])}))"
    )
    response = subprocess.run(
        [sys.executable, "-c", helper, str(Path(__file__).resolve().parents[1]),
         str(ledger), str(anchor)], input=SECRET, capture_output=True,
        check=True, timeout=12,
    )
    assert json.loads(response.stdout) == {
        "sequence": 105, "generation": 106, "events": 2,
    }


def test_backup_only_cannot_supply_trusted_sequence(tmp_path):
    ledger, anchor = setup(tmp_path)
    with pytest.raises(RecoveryBlocked, match="checkpoint_rollback_detected"):
        verify(ledger, anchor, floor=105)
    with pytest.raises(RecoveryBlocked, match="checkpoint_trusted_floor_missing"):
        load(ledger, anchor, SECRET, minimum_sequence=0,
             minimum_public_generation=103)


def test_rollback_with_independent_minimum_rejected(tmp_path):
    ledger, anchor = setup(tmp_path)
    old_head = (anchor / "head.json").read_bytes()
    old_entry = (ledger / "safety-000000000104.json").read_bytes()
    append(ledger, anchor, SECRET, events=SECOND, sequence=105,
           last_public_generation=106, minimum_sequence=104,
           minimum_public_generation=103)
    (ledger / "safety-000000000105.json").unlink()
    (ledger / "safety-000000000104.json").write_bytes(old_entry)
    (anchor / "head.json").write_bytes(old_head)
    with pytest.raises(RecoveryBlocked, match="checkpoint_rollback_detected"):
        verify(ledger, anchor, floor=105, generation=106)


def test_public_generation_floor_rejects_valid_but_old_anchor(tmp_path):
    ledger, anchor = setup(tmp_path)
    with pytest.raises(RecoveryBlocked, match="checkpoint_rollback_detected"):
        verify(ledger, anchor, floor=104, generation=104)


@pytest.mark.parametrize("case,expected", [
    ("missing_anchor", "checkpoint_missing_or_corrupt"),
    ("missing_entry", "checkpoint_history_incomplete"),
    ("extra_entry", "checkpoint_history_incomplete"),
    ("tampered_entry", "checkpoint_signature_invalid"),
    ("tampered_anchor", "checkpoint_signature_invalid"),
    ("wrong_key", "checkpoint_signature_invalid"),
    ("anchor_pending", "checkpoint_anchor_unexpected_file"),
])
def test_stale_missing_corrupt_or_uncommitted_state_blocks(tmp_path, case, expected):
    ledger, anchor = setup(tmp_path)
    entry = ledger / "safety-000000000104.json"
    head = anchor / "head.json"
    key = SECRET
    if case == "missing_anchor":
        head.unlink()
    elif case == "missing_entry":
        entry.unlink()
    elif case == "extra_entry":
        (ledger / "safety-000000000105.json").write_text("{}", encoding="utf-8")
    elif case == "tampered_entry":
        data = json.loads(entry.read_bytes())
        data["events"] = [{"kind": "hide_work", "work_id": 1}]
        entry.write_bytes(stable_bytes(data))
    elif case == "tampered_anchor":
        data = json.loads(head.read_bytes())
        data["sequence"] = 105
        head.write_bytes(stable_bytes(data))
    elif case == "wrong_key":
        key = b"another-owned-synthetic-signing-key"
    elif case == "anchor_pending":
        (anchor / "pending-fault").write_bytes(b"partial")
    with pytest.raises(RecoveryBlocked, match=expected):
        verify(ledger, anchor, secret=key)


def test_monotonic_sequence_generation_and_duplicates_required(tmp_path):
    ledger, anchor = setup(tmp_path)
    for sequence, generation, events in [
        (104, 103, SECOND), (106, 103, SECOND), (105, 102, SECOND),
        (105, 103, FIRST),
    ]:
        with pytest.raises(RecoveryBlocked):
            append(ledger, anchor, SECRET, events=events, sequence=sequence,
                   last_public_generation=generation, minimum_sequence=104,
                   minimum_public_generation=103)
    assert verify(ledger, anchor)[0]["sequence"] == 104


def test_checkpoint_directory_must_be_separate(tmp_path):
    ledger = tmp_path / "ledger"
    ledger.mkdir()
    with pytest.raises(RecoveryBlocked, match="checkpoint_storage_separation_invalid"):
        bootstrap(ledger, ledger, SECRET, FIRST, 104, 103)


def test_empty_key_and_missing_entry_never_create_trusted_state(tmp_path):
    ledger = tmp_path / "ledger"
    anchor = tmp_path / "anchor"
    ledger.mkdir()
    anchor.mkdir()
    with pytest.raises(RecoveryBlocked, match="checkpoint_key_unavailable"):
        bootstrap(ledger, anchor, b"short", FIRST, 104, 103)
    assert list(ledger.iterdir()) == [] and list(anchor.iterdir()) == []
