"""SP-09 합성 실패 도메인: 외부 신뢰 하한과 서명 원장 공동 롤백 검증.

같은 PC의 일회용 디렉터리 세 개로 서로 다른 장애 범위를 모의한다.
실제 오프호스트·불변 저장소·권한 분리 또는 동시 writer CAS를 입증하지 않는다.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import tempfile

from safety_manifest import RecoveryBlocked, sha256, stable_bytes
from trusted_checkpoint import append, bootstrap, load


FIRST_EVENTS = [{"kind": "hide_work", "work_id": 2}]
SECOND_EVENTS = [{"kind": "block_url", "url_digest": sha256(b"https://example.invalid/blocked")}]


def _floor_document(sequence: int, generation: int, key: bytes) -> dict:
    payload = {"format": 1, "sequence": sequence, "public_generation": generation}
    return {
        **payload,
        "signature": hmac.new(key, stable_bytes(payload), hashlib.sha256).hexdigest(),
    }


def _read_floor(path: Path, key: bytes) -> tuple[int, int]:
    if path.is_symlink():
        raise RecoveryBlocked("trusted_floor_untrusted_path")
    try:
        raw = path.read_bytes()
        if len(raw) > 8192:
            raise RecoveryBlocked("trusted_floor_oversized")
        document = json.loads(raw)
    except (OSError, ValueError, UnicodeDecodeError):
        raise RecoveryBlocked("trusted_floor_missing_or_corrupt") from None
    if (not isinstance(document, dict)
            or set(document) != {"format", "sequence", "public_generation", "signature"}
            or document["format"] != 1
            or type(document["sequence"]) is not int or document["sequence"] < 1
            or type(document["public_generation"]) is not int
            or document["public_generation"] < 0
            or not isinstance(document["signature"], str)):
        raise RecoveryBlocked("trusted_floor_structure_invalid")
    expected = _floor_document(document["sequence"], document["public_generation"], key)
    if not hmac.compare_digest(document["signature"], expected["signature"]):
        raise RecoveryBlocked("trusted_floor_signature_invalid")
    return document["sequence"], document["public_generation"]


def _publish_floor(path: Path, sequence: int, generation: int, key: bytes) -> None:
    """합성 디스크에 한 파일을 원자 교체한다. 독립 CAS나 불변성은 제공하지 않는다."""
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix="floor-pending-", delete=False,
        ) as stream:
            pending = Path(stream.name)
            stream.write(stable_bytes(_floor_document(sequence, generation, key)))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)
    except OSError:
        raise RecoveryBlocked("trusted_floor_write_failed") from None


def _advance_floor(path: Path, sequence: int, generation: int, key: bytes) -> None:
    previous_sequence, previous_generation = _read_floor(path, key)
    if sequence <= previous_sequence or generation < previous_generation:
        raise RecoveryBlocked("trusted_floor_non_monotonic_update")
    _publish_floor(path, sequence, generation, key)


def _verify_with_floor(ledger: Path, anchor: Path, floor: Path,
                       ledger_key: bytes, floor_key: bytes) -> tuple[int, int]:
    sequence, generation = _read_floor(floor, floor_key)
    record, actual_generation = load(
        ledger, anchor, ledger_key,
        minimum_sequence=sequence, minimum_public_generation=generation,
    )
    return record["sequence"], actual_generation


def _must_block(cases: list[dict], name: str, reason: str, operation) -> None:
    try:
        operation()
    except RecoveryBlocked as exc:
        if str(exc) != reason:
            raise AssertionError(f"{name}: {reason} 예상, {exc} 관찰") from exc
        cases.append({"name": name, "status": "PASS", "observed": str(exc)})
        return
    raise AssertionError(f"{name}: 실패 폐쇄 예상, 허용됨")


def _must_match(cases: list[dict], name: str, expected: tuple[int, int], operation) -> None:
    actual = operation()
    if actual != expected:
        raise AssertionError(f"{name}: {expected} 예상, {actual} 관찰")
    cases.append({"name": name, "status": "PASS", "observed": {
        "sequence": actual[0], "public_generation": actual[1],
    }})


def run() -> dict:
    cases: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="sp09-trust-domain-") as temporary:
        root = Path(temporary)
        ledger = root / "recoverable" / "ledger"
        anchor = root / "recoverable" / "anchor"
        floor = root / "independent-floor" / "minimum.json"
        for directory in (ledger, anchor, floor.parent):
            directory.mkdir(parents=True)

        ledger_key = secrets.token_bytes(32)
        floor_key = secrets.token_bytes(32)
        first_entry = ledger / "safety-000000000104.json"
        second_entry = ledger / "safety-000000000105.json"
        head = anchor / "head.json"

        bootstrap(ledger, anchor, ledger_key, FIRST_EVENTS, 104, 103)
        _publish_floor(floor, 104, 103, floor_key)
        old_entry_bytes = first_entry.read_bytes()
        old_head_bytes = head.read_bytes()
        old_floor_bytes = floor.read_bytes()

        append(ledger, anchor, ledger_key, events=SECOND_EVENTS,
               sequence=105, last_public_generation=106,
               minimum_sequence=104, minimum_public_generation=103)
        _advance_floor(floor, 105, 106, floor_key)
        latest_entry_bytes = second_entry.read_bytes()
        latest_head_bytes = head.read_bytes()
        latest_floor_bytes = floor.read_bytes()

        verify = lambda: _verify_with_floor(ledger, anchor, floor, ledger_key, floor_key)
        _must_match(cases, "current_with_separate_floor", (105, 106), verify)

        second_entry.unlink()
        _must_block(cases, "missing_latest_ledger_record", "checkpoint_history_incomplete", verify)
        second_entry.write_bytes(latest_entry_bytes)

        head.write_bytes(old_head_bytes)
        _must_block(cases, "replayed_old_checkpoint_only", "checkpoint_rollback_detected", verify)
        head.write_bytes(latest_head_bytes)

        second_entry.unlink()
        first_entry.write_bytes(old_entry_bytes)
        head.write_bytes(old_head_bytes)
        _must_block(cases, "replayed_ledger_and_checkpoint", "checkpoint_rollback_detected", verify)
        second_entry.write_bytes(latest_entry_bytes)
        head.write_bytes(latest_head_bytes)

        floor.unlink()
        _must_block(cases, "independent_floor_missing", "trusted_floor_missing_or_corrupt", verify)
        floor.write_bytes(latest_floor_bytes)

        floor.write_bytes(latest_floor_bytes[:-1] + b"x")
        _must_block(cases, "independent_floor_corrupt", "trusted_floor_missing_or_corrupt", verify)
        floor.write_bytes(latest_floor_bytes)

        _must_block(cases, "incorrect_independent_floor_key", "trusted_floor_signature_invalid",
                    lambda: _verify_with_floor(ledger, anchor, floor, ledger_key, secrets.token_bytes(32)))
        _must_block(cases, "floor_sequence_decrease", "trusted_floor_non_monotonic_update",
                    lambda: _advance_floor(floor, 104, 103, floor_key))

        # 독립 신뢰 원본까지 이전 버전으로 복귀할 수 있는 동일 장애 도메인에서는
        # 이전 서명과 원장이 모두 정상으로 판정된다. 이 결과는 해결되지 않은 위험이다.
        second_entry.unlink()
        head.write_bytes(old_head_bytes)
        floor.write_bytes(old_floor_bytes)
        jointly_rolled_back = verify()
        if jointly_rolled_back != (104, 103):
            raise AssertionError("공동 롤백 위험 모형의 재생 공격이 재현되지 않음")
        cases.append({"name": "replayed_all_stores_same_failure_domain",
                      "status": "GAP_CONFIRMED", "observed": {
                          "accepted_sequence": 104, "accepted_public_generation": 103,
                      }})
        if first_entry.read_bytes() != old_entry_bytes:
            raise AssertionError("합성 백업 원본이 변경됨")

    return {
        "experiment": "sp09-trust-domain-001",
        "scope": "synthetic-local-files-only",
        "result": "PARTIAL_PASS_WITH_CONFIRMED_GAP",
        "checks_passed": sum(case["status"] == "PASS" for case in cases),
        "gaps_confirmed": sum(case["status"] == "GAP_CONFIRMED" for case in cases),
        "cases": cases,
        "cleanup_confirmed": True,
        "external_transfer": "BLOCKED_TOOL_SAFETY",
        "off_host_acl_immutable_storage": "NOT_RUN",
        "permanent_key_and_floor": "NOT_RUN",
        "multi_writer_atomicity": "NOT_RUN",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    output = options.output
    if output.exists():
        parser.error("이미 존재하는 증거를 덮어쓸 수 없습니다")
    if not output.parent.is_dir():
        parser.error("증거 부모 디렉터리를 먼저 만들어야 합니다")
    result = run()
    with output.open("xb") as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    print(f"{result['result']}: {result['checks_passed']} PASS, {result['gaps_confirmed']} GAP_CONFIRMED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
