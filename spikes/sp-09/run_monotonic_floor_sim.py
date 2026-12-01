"""SP-09 외부 floor API 계약의 로컬 동시성·장애 시나리오 원시 증거 생성."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import secrets
import tempfile
import threading

from monotonic_floor_api import (
    FloorConflict, FloorRejected, FloorUnavailable, InMemoryFloorSimulator,
    checkpoint_sha256, publish_after_cas, stage_advance, verified_gate,
)
from safety_manifest import RecoveryBlocked, sha256
from trusted_checkpoint import bootstrap


FIRST_EVENTS = [{"kind": "hide_work", "work_id": 2}]
SECOND_EVENTS = [{"kind": "block_url", "url_digest": sha256(b"https://example.invalid/denied")}]
THIRD_EVENTS = [{"kind": "hide_work", "work_id": 1}]


def _fixture(root: Path):
    ledger = root / "ledger"
    anchor = root / "anchor"
    ledger.mkdir(parents=True)
    anchor.mkdir(parents=True)
    key = secrets.token_bytes(32)
    bootstrap(ledger, anchor, key, FIRST_EVENTS, 104, 103)
    api = InMemoryFloorSimulator(
        sequence=104, public_generation=103, head_sha256=checkpoint_sha256(anchor),
    )
    return ledger, anchor, key, api


def _assert_block(operation, expected: str) -> None:
    try:
        operation()
    except RecoveryBlocked as exc:
        if str(exc) != expected:
            raise AssertionError(f"예상 차단 {expected}, 실제 {exc}") from exc
    else:
        raise AssertionError(f"차단 실패: {expected}")


def run() -> dict:
    cases: list[dict] = []

    def add(name: str, observed: dict) -> None:
        cases.append({"name": name, "status": "PASS", "observed": observed})

    with tempfile.TemporaryDirectory(prefix="sp09-monotonic-floor-") as base:
        root = Path(base)
        # 각 시나리오는 별도 로컬 디렉터리·메모리 API 인스턴스 사용.
        race_root = root / "concurrency"
        race_root.mkdir()
        _, _, _, race_api = _fixture(race_root)
        observed = race_api.get()
        barrier = threading.Barrier(8)

        def compete(index: int):
            digest = hashlib.sha256(f"writer-{index}".encode()).hexdigest()
            barrier.wait(timeout=10)
            try:
                state = race_api.compare_and_swap(
                    observed.revision, sequence=105, public_generation=106,
                    head_sha256=digest,
                )
                return "accepted", state, index
            except FloorConflict:
                return "conflict", None, index

        with ThreadPoolExecutor(max_workers=8) as executor:
            winners = list(executor.map(compete, range(8)))
        accepted = [row for row in winners if row[0] == "accepted"]
        conflicts = [row for row in winners if row[0] == "conflict"]
        assert len(accepted) == 1 and len(conflicts) == 7
        assert race_api.get().revision == 2
        add("concurrent_8_writer_cas", {
            "accepted": 1, "conflicted": 7,
            "final_revision": race_api.get().revision,
            "final_sequence": race_api.get().sequence,
        })

        try:
            race_api.compare_and_swap(
                2, sequence=104, public_generation=103, head_sha256="a" * 64,
            )
        except FloorRejected as exc:
            assert str(exc) == "floor_non_monotonic_or_invalid"
            add("monotonic_rollback_rejected", {"reason": str(exc)})
        else:
            raise AssertionError("floor 역행을 허용함")

        fault_root = root / "partial-failure"
        fault_root.mkdir()
        ledger, anchor, key, api = _fixture(fault_root)
        old_head = (anchor / "head.json").read_bytes()
        first = api.get()
        assert verified_gate(ledger, anchor, key, api) == first
        candidate = stage_advance(
            ledger, anchor, key, first, SECOND_EVENTS, fault_root / "staged",
            public_generation=106,
        )
        next_floor = api.compare_and_swap(
            first.revision, sequence=candidate.sequence,
            public_generation=candidate.public_generation,
            head_sha256=candidate.head_sha256,
        )
        assert next_floor.sequence == 105 and next_floor.revision == 2

        try:
            publish_after_cas(ledger, anchor, api, candidate, fail_after="floor")
        except OSError as exc:
            assert str(exc) == "synthetic_failure_after_floor"
        else:
            raise AssertionError("floor 선행 갱신 직후 실패 주입 미발생")
        _assert_block(lambda: verified_gate(ledger, anchor, key, api),
                      "checkpoint_rollback_detected")
        add("floor_committed_ledger_absent", {
            "floor_sequence": 105, "ledger_sequence": 104,
            "gate": "checkpoint_rollback_detected",
        })

        try:
            publish_after_cas(ledger, anchor, api, candidate, fail_after="ledger")
        except OSError as exc:
            assert str(exc) == "synthetic_failure_after_ledger"
        else:
            raise AssertionError("원장 기록 후 실패 주입 미발생")
        _assert_block(lambda: verified_gate(ledger, anchor, key, api),
                      "checkpoint_rollback_detected")
        add("floor_committed_ledger_only", {
            "floor_sequence": 105, "checkpoint_sequence": 104,
            "gate": "checkpoint_rollback_detected",
        })

        publish_after_cas(ledger, anchor, api, candidate)
        assert verified_gate(ledger, anchor, key, api).sequence == 105
        add("same_candidate_idempotent_resume", {
            "gate": "ALLOW_SYNTHETIC", "sequence": 105,
            "revision": api.get().revision,
        })

        (anchor / "head.json").write_bytes(old_head)
        _assert_block(lambda: verified_gate(ledger, anchor, key, api),
                      "checkpoint_rollback_detected")
        add("old_signed_checkpoint_replay", {
            "gate": "checkpoint_rollback_detected",
            "unchanged_external_sequence": 105,
        })
        (anchor / "head.json").write_bytes((candidate.anchor / "head.json").read_bytes())

        api.read_available = False
        _assert_block(lambda: verified_gate(ledger, anchor, key, api),
                      "external_floor_unavailable")
        add("floor_get_unavailable_fail_closed", {
            "gate": "external_floor_unavailable",
        })
        api.read_available = True
        assert verified_gate(ledger, anchor, key, api).sequence == 105
        add("floor_get_restored", {"gate": "ALLOW_SYNTHETIC", "sequence": 105})

        current = api.get()
        candidate2 = stage_advance(
            ledger, anchor, key, current, THIRD_EVENTS, fault_root / "staged2",
            public_generation=107,
        )
        api.lose_next_write_ack = True
        try:
            api.compare_and_swap(
                current.revision, sequence=candidate2.sequence,
                public_generation=candidate2.public_generation,
                head_sha256=candidate2.head_sha256,
            )
        except FloorUnavailable as exc:
            assert str(exc) == "floor_write_result_unknown"
        else:
            raise AssertionError("CAS ACK 유실 주입 실패")
        _assert_block(lambda: verified_gate(ledger, anchor, key, api),
                      "checkpoint_rollback_detected")
        assert api.get().head_sha256 == candidate2.head_sha256
        publish_after_cas(ledger, anchor, api, candidate2)
        assert verified_gate(ledger, anchor, key, api).sequence == 106
        add("cas_ack_lost_read_reconcile", {
            "intermediate_gate": "checkpoint_rollback_detected",
            "reconciled_sequence": 106,
            "final_revision": api.get().revision,
        })

        # 현재 모형도 외부 backend의 독립 영속성을 증명할 수 없다.
        # 기존 trust-domain-001의 공동 rollback 확인을 해소했다고 표시하지 않는다.

    return {
        "experiment": "sp09-monotonic-floor-001",
        "scope": "single-host-in-memory-external-api-contract-simulation",
        "result": "PARTIAL_PASS_PRIOR_GAP_REMAINS",
        "cases": cases,
        "checks_passed": sum(case["status"] == "PASS" for case in cases),
        "previous_common_rollback": "GAP_CONFIRMED",
        "cleanup_confirmed": True,
        "real_external_api_or_host": "NOT_RUN",
        "durable_linearizable_storage_acl": "NOT_RUN",
        "distributed_atomic_publish": "NOT_RUN",
        "off_host_transfer": "BLOCKED_TOOL_SAFETY",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("기존 증거 덮어쓰기 금지")
    if not args.output.parent.is_dir():
        parser.error("증거 대상 디렉터리가 없습니다")
    outcome = run()
    with args.output.open("xb") as stream:
        stream.write(json.dumps(outcome, ensure_ascii=False, indent=2).encode() + b"\n")
    print(f"{outcome['result']}: {outcome['checks_passed']} PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
