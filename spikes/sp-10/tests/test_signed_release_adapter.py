"""SP-09 서명 원장과 SP-10 공개 게이트의 실제 연동 실패 경계."""

from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from release_gate import ReleaseBlocked, SyntheticReleaseStore, make_artifact, make_candidate
from signed_release_adapter import SignedReleaseAdapter
from trusted_checkpoint import append, bootstrap


SECRET = b"sp10-isolated-only-strong-checkpoint-key"
URL_OLD = "https://example.invalid/to-remove"
URL_SAFE = "https://example.invalid/approved"
COMMIT = "a" * 40


class SignedReleaseAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sp10-signed-tests-")
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.ledger = root / "ledger"
        self.anchor = root / "anchor"
        self.ledger.mkdir()
        self.anchor.mkdir()
        bootstrap(self.ledger, self.anchor, SECRET,
                  [{"kind": "hide_work", "work_id": 100}], 10, 10)
        self.version = 2
        self.db_identity = "a" * 32
        self.store = SyntheticReleaseStore(root / "releases")
        self.service = SignedReleaseAdapter(
            self.store, ledger=self.ledger, anchor=self.anchor, secret=SECRET,
            minimum_sequence=10, minimum_public_generation=10,
            expected_database_identity="a" * 32,
            database_state=lambda: (self.db_identity, self.version),
        )

    def candidate(self, url=URL_OLD, safety=10, minimum=2, maximum=3):
        files = make_artifact([{"name": "합성 작품", "url": url}])
        manifest = make_candidate(
            files, commit=COMMIT, safety_sequence=safety,
            schema_min=minimum, schema_max=maximum,
        )
        receipt = {
            "run_id": "mock-signed-test", "head_sha": COMMIT,
            "artifact_sha256": manifest["artifact_sha256"],
            "conclusion": "success",
            "checks": {"unit": "success", "security": "success", "safety": "success"},
        }
        return files, manifest, receipt

    def publish(self, candidate):
        return self.service.promote(*candidate, trusted_commit=COMMIT, smoke_ok=True)

    def block_old_url(self):
        append(
            self.ledger, self.anchor, SECRET,
            events=[{"kind": "block_url", "url_digest": sha256(URL_OLD.encode()).hexdigest()}],
            sequence=11, last_public_generation=11,
            minimum_sequence=10, minimum_public_generation=10,
        )
        self.service.minimum_sequence = 11
        self.service.minimum_public_generation = 11

    def test_verified_route_and_unavailable_paths(self):
        candidate = self.candidate()
        self.publish(candidate)
        self.assertEqual(self.service.route("/")[:2], (200, candidate[0]["index.html"]))
        self.assertEqual(self.service.route("/catalog.json")[:2], (200, candidate[0]["catalog.json"]))
        self.assertEqual(self.service.route("/releases/old")[0], 404)

    def test_signed_block_denies_existing_and_retested_old_url(self):
        old = self.candidate()
        self.publish(old)
        self.block_old_url()
        self.assertEqual(self.service.route("/")[0], 503)
        with self.assertRaisesRegex(ReleaseBlocked, "blocked_url_reexposed"):
            self.publish(self.candidate(safety=11))
        safe = self.candidate(url=URL_SAFE, safety=11)
        self.publish(safe)
        self.assertEqual(self.service.route("/")[:2], (200, safe[0]["index.html"]))

    def test_schema_change_closes_active_and_denies_rollback(self):
        safe = self.candidate(url=URL_SAFE, maximum=2)
        self.publish(safe)
        self.version = 3
        self.assertEqual(self.service.route("/")[0], 503)
        with self.assertRaisesRegex(ReleaseBlocked, "schema_incompatible"):
            self.publish(safe)
        self.assertEqual(self.store.active(), safe[1])

    def test_checkpoint_missing_or_corrupted_never_serves_artifact(self):
        self.publish(self.candidate())
        head = self.anchor / "head.json"
        original = head.read_bytes()
        head.write_bytes(b"{}")
        self.assertEqual(self.service.route("/")[0], 503)
        head.write_bytes(original)
        self.assertEqual(self.service.route("/")[0], 200)
        head.unlink()
        self.assertEqual(self.service.route("/")[0], 503)

    def test_trusted_floor_rejects_signed_history_replay(self):
        self.publish(self.candidate())
        old_anchor = (self.anchor / "head.json").read_bytes()
        self.block_old_url()
        (self.ledger / "safety-000000000011.json").unlink()
        (self.anchor / "head.json").write_bytes(old_anchor)
        self.assertEqual(self.service.route("/")[0], 503)

    def test_unavailable_or_unexpected_schema_fails_closed(self):
        self.publish(self.candidate())
        self.version = True
        self.assertEqual(self.service.route("/")[0], 503)
        self.version = 0
        self.assertEqual(self.service.route("/")[0], 503)
        self.service.database_state = lambda: (_ for _ in ()).throw(RuntimeError("db_off"))
        self.assertEqual(self.service.route("/")[0], 503)

    def test_same_schema_wrong_database_never_serves_or_promotes(self):
        candidate = self.candidate()
        self.publish(candidate)
        self.db_identity = "b" * 32
        self.assertEqual(self.service.route("/")[0], 503)
        with self.assertRaisesRegex(ReleaseBlocked, "database_identity_mismatch"):
            self.publish(candidate)
        self.assertEqual(self.store.active(), candidate[1])
        self.db_identity = "a" * 32
        self.assertEqual(self.service.route("/")[0], 200)

    def test_missing_or_malformed_database_identity_fails_closed(self):
        candidate = self.candidate()
        self.publish(candidate)
        for identity in (None, "", True, "invalid"):
            self.db_identity = identity
            self.assertEqual(self.service.route("/catalog.json")[0], 503)
            with self.assertRaises(ReleaseBlocked):
                self.publish(candidate)

    def test_artifact_changed_after_pointer_check_never_served(self):
        candidate = self.candidate()
        self.publish(candidate)
        active = self.store.active()
        folder = self.store.root / "releases" / active["artifact_sha256"]
        (folder / "index.html").write_bytes(b"forged")
        # active() 검증과 실제 읽기 사이의 변경을 가정한 경계 검증.
        with patch.object(self.store, "active", return_value=active):
            self.assertEqual(self.service.route("/")[0], 503)


if __name__ == "__main__":
    unittest.main()
