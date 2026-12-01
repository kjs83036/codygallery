"""외부 floor API 모형의 경쟁·부분 장애·재생 경계 회귀."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monotonic_floor_api import (
    FloorConflict, FloorRejected, FloorUnavailable, InMemoryFloorSimulator,
    checkpoint_sha256, publish_after_cas, stage_advance, verified_gate,
)
from safety_manifest import RecoveryBlocked, sha256
from trusted_checkpoint import bootstrap


FIRST_EVENTS = [{"kind": "hide_work", "work_id": 2}]
SECOND_EVENTS = [{"kind": "block_url", "url_digest": sha256(b"https://example.invalid/a")}]
THIRD_EVENTS = [{"kind": "hide_work", "work_id": 3}]


class MonotonicFloorContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sp09-floor-unit-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / "ledger"
        self.anchor = self.root / "anchor"
        self.ledger.mkdir()
        self.anchor.mkdir()
        self.key = secrets.token_bytes(32)
        bootstrap(self.ledger, self.anchor, self.key, FIRST_EVENTS, 104, 103)
        self.api = InMemoryFloorSimulator(
            sequence=104, public_generation=103,
            head_sha256=checkpoint_sha256(self.anchor),
        )

    def _candidate(self, label="staged", events=SECOND_EVENTS):
        return stage_advance(
            self.ledger, self.anchor, self.key, self.api.get(),
            events, self.root / label, public_generation=106,
        )

    def _cas(self, candidate):
        old = self.api.get()
        return self.api.compare_and_swap(
            old.revision, sequence=candidate.sequence,
            public_generation=candidate.public_generation,
            head_sha256=candidate.head_sha256,
        )

    def _gate(self):
        return verified_gate(self.ledger, self.anchor, self.key, self.api)

    def test_8_concurrent_writers_one_cas_winner(self):
        old = self.api.get()
        barrier = threading.Barrier(8)

        def write(index):
            barrier.wait(timeout=10)
            try:
                self.api.compare_and_swap(
                    old.revision, sequence=105, public_generation=106,
                    head_sha256=hashlib.sha256(str(index).encode()).hexdigest(),
                )
                return "ok"
            except FloorConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(write, range(8)))
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("conflict"), 7)
        self.assertEqual(self.api.get().revision, old.revision + 1)

    def test_stale_revision_and_non_monotonic_sequence_rejected(self):
        candidate = self._candidate()
        self._cas(candidate)
        with self.assertRaisesRegex(FloorConflict, "floor_cas_conflict"):
            self.api.compare_and_swap(
                1, sequence=106, public_generation=107, head_sha256="f" * 64,
            )
        with self.assertRaisesRegex(FloorRejected, "floor_non_monotonic_or_invalid"):
            self.api.compare_and_swap(
                2, sequence=104, public_generation=100, head_sha256="e" * 64,
            )
        with self.assertRaisesRegex(FloorRejected, "floor_non_monotonic_or_invalid"):
            self.api.compare_and_swap(
                2, sequence=106, public_generation=105, head_sha256="e" * 64,
            )
        self.assertEqual(self.api.get().sequence, 105)

    def test_floor_first_partial_failure_then_idempotent_resume(self):
        candidate = self._candidate()
        self._cas(candidate)
        with self.assertRaisesRegex(OSError, "synthetic_failure_after_floor"):
            publish_after_cas(self.ledger, self.anchor, self.api, candidate, fail_after="floor")
        with self.assertRaisesRegex(RecoveryBlocked, "checkpoint_rollback_detected"):
            self._gate()
        with self.assertRaisesRegex(OSError, "synthetic_failure_after_ledger"):
            publish_after_cas(self.ledger, self.anchor, self.api, candidate, fail_after="ledger")
        with self.assertRaisesRegex(RecoveryBlocked, "checkpoint_rollback_detected"):
            self._gate()
        publish_after_cas(self.ledger, self.anchor, self.api, candidate)
        self.assertEqual(self._gate().sequence, 105)
        self.assertEqual(self.api.get().revision, 2)

    def test_floor_read_failure_and_second_read_change_fail_closed(self):
        self.api.read_available = False
        with self.assertRaisesRegex(RecoveryBlocked, "external_floor_unavailable"):
            self._gate()
        self.api.read_available = True
        self.assertEqual(self._gate().sequence, 104)

        class FlippingAPI:
            def __init__(self, inner):
                self.inner = inner
                self.reads = 0

            def get(self):
                self.reads += 1
                if self.reads == 2:
                    self.inner.compare_and_swap(
                        1, sequence=105, public_generation=106,
                        head_sha256="a" * 64,
                    )
                return self.inner.get()

        with self.assertRaisesRegex(RecoveryBlocked, "external_floor_changed_during_verification"):
            verified_gate(self.ledger, self.anchor, self.key, FlippingAPI(self.api))

    def test_replayed_old_checkpoint_and_conflicting_candidate_rejected(self):
        old_checkpoint = (self.anchor / "head.json").read_bytes()
        a = self._candidate("a", SECOND_EVENTS)
        b = self._candidate("b", THIRD_EVENTS)
        self._cas(b)
        with self.assertRaisesRegex(RecoveryBlocked, "external_floor_candidate_mismatch"):
            publish_after_cas(self.ledger, self.anchor, self.api, a)
        publish_after_cas(self.ledger, self.anchor, self.api, b)
        self.assertEqual(self._gate().sequence, 105)
        (self.anchor / "head.json").write_bytes(old_checkpoint)
        with self.assertRaisesRegex(RecoveryBlocked, "checkpoint_rollback_detected"):
            self._gate()

    def test_lost_cas_ack_reconciles_without_repeating_cas(self):
        candidate = self._candidate()
        self.api.lose_next_write_ack = True
        with self.assertRaisesRegex(FloorUnavailable, "floor_write_result_unknown"):
            self._cas(candidate)
        with self.assertRaisesRegex(RecoveryBlocked, "checkpoint_rollback_detected"):
            self._gate()
        self.assertEqual(self.api.get().head_sha256, candidate.head_sha256)
        publish_after_cas(self.ledger, self.anchor, self.api, candidate)
        self.assertEqual(self._gate().revision, 2)

    def test_simulator_can_be_reset_with_old_state_gap_remains(self):
        old_digest = checkpoint_sha256(self.anchor)
        stale = self.root / "stale"
        old_ledger = stale / "ledger"
        old_anchor = stale / "anchor"
        shutil.copytree(self.ledger, old_ledger)
        shutil.copytree(self.anchor, old_anchor)
        candidate = self._candidate()
        self._cas(candidate)
        publish_after_cas(self.ledger, self.anchor, self.api, candidate)
        self.assertEqual(self._gate().sequence, 105)
        self.assertEqual(checkpoint_sha256(old_anchor), old_digest)
        with self.assertRaisesRegex(RecoveryBlocked, "checkpoint_rollback_detected"):
            verified_gate(old_ledger, old_anchor, self.key, self.api)
        rollbackable_api = InMemoryFloorSimulator(
            sequence=104, public_generation=103, head_sha256=old_digest,
        )
        self.assertEqual(verified_gate(old_ledger, old_anchor, self.key, rollbackable_api).sequence, 104)

    def test_stage_requires_exact_external_checkpoint_digest(self):
        fake_floor = InMemoryFloorSimulator(
            sequence=104, public_generation=103, head_sha256="f" * 64,
        )
        with self.assertRaisesRegex(RecoveryBlocked, "external_floor_checkpoint_mismatch"):
            stage_advance(
                self.ledger, self.anchor, self.key, fake_floor.get(),
                SECOND_EVENTS, self.root / "invalid-stage", public_generation=106,
            )


if __name__ == "__main__":
    unittest.main()
