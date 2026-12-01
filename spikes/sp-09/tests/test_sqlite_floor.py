"""별도 SQLite DB 단조 floor: 프로세스 CAS·재시작·손상·공동 rollback 회귀."""

import hashlib
from contextlib import closing
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monotonic_floor_api import (
    FloorConflict, FloorRejected, FloorUnavailable, checkpoint_sha256,
    publish_after_cas, stage_advance, verified_gate,
)
from safety_manifest import RecoveryBlocked, sha256
from sqlite_floor import SQLiteFloorAPI, initialize_sqlite_floor
from trusted_checkpoint import bootstrap


START = [{"kind": "hide_work", "work_id": 2}]
NEXT = [{"kind": "block_url", "url_digest": sha256(b"https://example.invalid/a")}]
MODULE_ROOT = Path(__file__).resolve().parents[1]


class SQLiteFloorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sp09-sqlite-floor-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / "ledger"
        self.anchor = self.root / "anchor"
        self.floor_dir = self.root / "floor-store"
        for directory in (self.ledger, self.anchor, self.floor_dir):
            directory.mkdir(mode=0o700)
        self.db = self.floor_dir / "floor.db"
        self.key = secrets.token_bytes(32)
        bootstrap(self.ledger, self.anchor, self.key, START, 104, 103)
        initialize_sqlite_floor(
            self.db, ledger=self.ledger, anchor=self.anchor,
            sequence=104, public_generation=103,
            head_sha256=checkpoint_sha256(self.anchor),
        )
        self.api = self._open()

    def _open(self):
        return SQLiteFloorAPI(self.db, ledger=self.ledger, anchor=self.anchor)

    def _advance(self):
        current = self.api.get()
        staged = stage_advance(
            self.ledger, self.anchor, self.key, current, NEXT,
            self.root / "staged", public_generation=106,
        )
        updated = self.api.compare_and_swap(
            current.revision, sequence=staged.sequence,
            public_generation=staged.public_generation,
            head_sha256=staged.head_sha256,
        )
        return staged, updated

    def test_restart_new_process_read_and_checkpoint_publish(self):
        original = self.api.get()
        self.assertEqual(verified_gate(self.ledger, self.anchor, self.key, self.api), original)
        staged, updated = self._advance()
        with self.assertRaisesRegex(RecoveryBlocked, "checkpoint_rollback_detected"):
            verified_gate(self.ledger, self.anchor, self.key, self.api)
        publish_after_cas(self.ledger, self.anchor, self.api, staged)
        self.assertEqual(verified_gate(self.ledger, self.anchor, self.key, self._open()),
                         updated)

        # 프로세스 메모리를 모두 비운 새 인터프리터에서도 DB 값이 유지된다.
        code = textwrap.dedent("""
            from pathlib import Path
            import sys
            sys.path.insert(0, sys.argv[1])
            from sqlite_floor import SQLiteFloorAPI
            api = SQLiteFloorAPI(Path(sys.argv[2]), ledger=Path(sys.argv[3]),
                                 anchor=Path(sys.argv[4]))
            result = api.get()
            print(f"{result.revision},{result.sequence},{result.public_generation},{result.head_sha256}")
        """)
        result = subprocess.run(
            [sys.executable, "-c", code, str(MODULE_ROOT), str(self.db),
             str(self.ledger), str(self.anchor)],
            capture_output=True, text=True, timeout=15, check=True,
        )
        self.assertEqual(
            result.stdout.strip(),
            f"2,105,106,{staged.head_sha256}",
        )

    def test_six_independent_processes_have_one_cas_winner(self):
        code = textwrap.dedent("""
            from pathlib import Path
            import hashlib
            import sys
            sys.path.insert(0, sys.argv[1])
            from sqlite_floor import SQLiteFloorAPI
            from monotonic_floor_api import FloorConflict
            db, ledger, anchor, writer = sys.argv[2:]
            api = SQLiteFloorAPI(Path(db), ledger=Path(ledger), anchor=Path(anchor))
            sys.stdin.readline()
            try:
                api.compare_and_swap(
                    1, sequence=105, public_generation=106,
                    head_sha256=hashlib.sha256(writer.encode()).hexdigest(),
                )
                print("winner")
            except FloorConflict:
                print("conflict")
        """)
        children = [
            subprocess.Popen(
                [sys.executable, "-c", code, str(MODULE_ROOT), str(self.db),
                 str(self.ledger), str(self.anchor), str(index)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True,
            )
            for index in range(6)
        ]
        try:
            for child in children:
                child.stdin.write("go\n")
                child.stdin.flush()
                child.stdin.close()
            results = []
            for child in children:
                self.assertEqual(child.wait(timeout=15), 0, child.stderr.read())
                self.assertEqual(child.stderr.read(), "")
                results.append(child.stdout.read().strip())
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)
                if child.stdout:
                    child.stdout.close()
                if child.stderr:
                    child.stderr.close()
        self.assertEqual(results.count("winner"), 1)
        self.assertEqual(results.count("conflict"), 5)
        self.assertEqual(self._open().get().revision, 2)
        self.assertEqual(self._open().get().sequence, 105)

    def test_monotonic_sequence_generation_head_and_revision(self):
        start = self.api.get()
        digest = hashlib.sha256(b"second").hexdigest()
        for sequence, generation, head in [
            (104, 103, digest),
            (106, 103, digest),
            (105, 102, digest),
            (105, 103, start.head_sha256),
            (105, 103, "G" * 64),
            (True, 103, digest),
            (2**63, 103, digest),
            (105, 2**63, digest),
        ]:
            with self.subTest(sequence=sequence, generation=generation, head=head):
                with self.assertRaises(FloorRejected):
                    self.api.compare_and_swap(
                        1, sequence=sequence, public_generation=generation,
                        head_sha256=head,
                    )
        updated = self.api.compare_and_swap(
            1, sequence=105, public_generation=103, head_sha256=digest,
        )
        self.assertEqual(updated.revision, 2)
        with self.assertRaises(FloorConflict):
            self.api.compare_and_swap(
                1, sequence=106, public_generation=104,
                head_sha256=hashlib.sha256(b"third").hexdigest(),
            )
        self.assertEqual(self._open().get(), updated)

    def test_existing_reader_observes_another_connection_commit_without_cache(self):
        observer = self._open()
        first = observer.get()
        writer = self._open()
        committed = writer.compare_and_swap(
            first.revision, sequence=first.sequence + 1,
            public_generation=first.public_generation,
            head_sha256=hashlib.sha256(b"new-head").hexdigest(),
        )
        self.assertEqual(observer.get(), committed)

    def test_damaged_database_or_changed_row_fail_closed(self):
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("UPDATE floor_state SET sequence=999")
        with self.assertRaisesRegex(FloorUnavailable, "floor_read_corrupt"):
            self._open().get()
        with self.assertRaisesRegex(RecoveryBlocked, "external_floor_unavailable"):
            verified_gate(self.ledger, self.anchor, self.key, self._open())

    def test_invalid_sqlite_bytes_fail_closed(self):
        self.db.write_bytes(b"not a sqlite database")
        with self.assertRaises(FloorUnavailable):
            self._open().get()

    def test_missing_file_refuses_creation_and_publication(self):
        self.db.unlink()
        with self.assertRaises(FloorUnavailable):
            self._open()
        self.assertFalse(self.db.exists())

    def test_database_cannot_be_placed_inside_ledger(self):
        with self.assertRaisesRegex(FloorRejected, "floor_storage_not_separate"):
            initialize_sqlite_floor(
                self.ledger / "wrong.db", ledger=self.ledger, anchor=self.anchor,
                sequence=104, public_generation=103,
                head_sha256=checkpoint_sha256(self.anchor),
            )
        self.assertFalse((self.ledger / "wrong.db").exists())

    def test_database_parent_cannot_contain_ledger_or_anchor(self):
        with self.assertRaisesRegex(FloorRejected, "floor_storage_not_separate"):
            initialize_sqlite_floor(
                self.root / "wrong.db", ledger=self.ledger, anchor=self.anchor,
                sequence=104, public_generation=103,
                head_sha256=checkpoint_sha256(self.anchor),
            )
        self.assertFalse((self.root / "wrong.db").exists())

    def test_permission_check_blocks_unverified_directory(self):
        with patch("sqlite_floor._secure_path", side_effect=FloorUnavailable(
            "floor_permissions_unverified",
        )):
            with self.assertRaisesRegex(FloorUnavailable, "floor_permissions_unverified"):
                self._open().get()

    @unittest.skipUnless(os.name == "nt", "Windows 실제 DACL 적용 테스트")
    def test_windows_rejects_everyone_read_acl(self):
        changed = subprocess.run(
            ["icacls", str(self.floor_dir), "/grant", "*S-1-1-0:(OI)(CI)(RX)"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(changed.returncode, 0, changed.stderr)
        try:
            with self.assertRaisesRegex(FloorUnavailable, "floor_permissions_unverified"):
                self._open().get()
        finally:
            restored = subprocess.run(
                ["icacls", str(self.floor_dir), "/remove:g", "*S-1-1-0"],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(restored.returncode, 0, restored.stderr)

    @unittest.skipUnless(os.name == "posix", "POSIX 실제 파일 모드 테스트")
    def test_posix_rejects_group_read(self):
        self.floor_dir.chmod(0o750)
        try:
            with self.assertRaisesRegex(FloorUnavailable, "floor_permissions_unverified"):
                self._open().get()
        finally:
            self.floor_dir.chmod(0o700)

    def test_ledger_and_floor_joint_replay_gap_remains(self):
        backup = self.root / "old-state"
        backup.mkdir()
        for source in (self.ledger, self.anchor, self.floor_dir):
            shutil.copytree(source, backup / source.name)
        staged, updated = self._advance()
        publish_after_cas(self.ledger, self.anchor, self.api, staged)
        self.assertEqual(verified_gate(self.ledger, self.anchor, self.key,
                                       self._open()), updated)

        # DB만 과거로 복원하면 최신 체크포인트와 일치하지 않는다.
        shutil.copy2(backup / "floor-store" / "floor.db", self.db)
        with self.assertRaisesRegex(RecoveryBlocked, "external_floor_checkpoint_mismatch"):
            verified_gate(self.ledger, self.anchor, self.key, self._open())

        # 원장·체크포인트까지 함께 실제 파일을 과거로 복구하면 구세대가 통과한다.
        shutil.rmtree(self.ledger)
        shutil.rmtree(self.anchor)
        shutil.copytree(backup / "ledger", self.ledger)
        shutil.copytree(backup / "anchor", self.anchor)
        replayed = verified_gate(self.ledger, self.anchor, self.key, self._open())
        self.assertEqual(replayed.sequence, 104)
        self.assertEqual(replayed.public_generation, 103)
        self.assertNotEqual(replayed, updated)


if __name__ == "__main__":
    unittest.main()
