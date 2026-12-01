"""SP-09 단일 호스트 SQLite 단조 하한 실험 어댑터.

원장/체크포인트와 별도 폴더의 기존 DB를 매 요청 새 연결로 조회한다.
BEGIN IMMEDIATE + SQLite 트랜잭션으로 별도 프로세스 간 CAS를 직렬화한다.
이 DB와 서명 원장을 함께 과거 복사본으로 되돌리면 감지할 수 없다.
ACL 검사는 일반적인 외부 쓰기 경로를 차단하기 위한 국소 방어이며,
동일 OS 사용자·관리자의 수정, 소유자 인증 또는 오프호스트 보존 증명이 아니다.
"""

from __future__ import annotations

import ctypes
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
from functools import lru_cache

from monotonic_floor_api import (
    FloorConflict, FloorRejected, FloorState, FloorUnavailable, _valid_digest,
)


MAX_SEQUENCE = (1 << 63) - 1
ALLOWED_WINDOWS_SIDS = {"S-1-5-18", "S-1-5-32-544", "S-1-3-4"}


@lru_cache(maxsize=1)
def _windows_user_sid() -> str:
    try:
        output = subprocess.run(
            ["whoami", "/user", "/fo", "csv"], capture_output=True,
            text=True, check=True, timeout=5,
        ).stdout
        candidates = re.findall(r"S-1-5-(?:[0-9]+-)+[0-9]+", output)
        if len(candidates) != 1:
            raise ValueError("ambiguous_windows_owner")
        return candidates[0]
    except (OSError, subprocess.SubprocessError, ValueError):
        raise FloorUnavailable("floor_permissions_unverified") from None


def _windows_restricted_acl(path: Path) -> bool:
    """DACL의 모든 allow ACE를 현재 사용자·SYSTEM·관리자·OWNER RIGHTS로 제한."""
    from ctypes import wintypes

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi.GetAce.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi.GetAce.restype = wintypes.BOOL
    advapi.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi.ConvertSidToStringSidW.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]

    class ACL(ctypes.Structure):
        _fields_ = [
            ("revision", ctypes.c_ubyte), ("sbz1", ctypes.c_ubyte),
            ("size", ctypes.c_ushort), ("ace_count", ctypes.c_ushort),
            ("sbz2", ctypes.c_ushort),
        ]

    dacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    code = advapi.GetNamedSecurityInfoW(
        str(path), 1, 4, None, None, ctypes.byref(dacl), None,
        ctypes.byref(descriptor),
    )
    if code != 0 or not dacl.value:
        if descriptor.value:
            kernel.LocalFree(descriptor)
        return False
    try:
        allowed = ALLOWED_WINDOWS_SIDS | {_windows_user_sid()}
        acl = ctypes.cast(dacl, ctypes.POINTER(ACL)).contents
        if not acl.ace_count:
            return False
        for index in range(acl.ace_count):
            ace = ctypes.c_void_p()
            if not advapi.GetAce(dacl, index, ctypes.byref(ace)):
                return False
            # 일반 허용(0)만 허용한다. 다른 ACE 형식은 해석 불가로 거부한다.
            if ctypes.c_ubyte.from_address(ace.value).value != 0:
                return False
            sid_ptr = ctypes.c_void_p()
            if not advapi.ConvertSidToStringSidW(
                ctypes.c_void_p(ace.value + 8), ctypes.byref(sid_ptr),
            ):
                return False
            try:
                if ctypes.wstring_at(sid_ptr) not in allowed:
                    return False
            finally:
                kernel.LocalFree(sid_ptr)
        return True
    finally:
        kernel.LocalFree(descriptor)


def _secure_path(path: Path, *, directory: bool) -> None:
    try:
        info = path.lstat()
        if path.is_symlink() or (
            os.name == "nt"
            and info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise FloorUnavailable("floor_untrusted_storage_path")
        if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
            raise FloorUnavailable("floor_untrusted_storage_path")
        if not directory and info.st_nlink != 1:
            raise FloorUnavailable("floor_untrusted_storage_path")
        if os.name == "nt":
            if not _windows_restricted_acl(path):
                raise FloorUnavailable("floor_permissions_unverified")
        elif (info.st_uid != os.getuid()
              or stat.S_IMODE(info.st_mode) & (0o077 if directory else 0o177)):
            raise FloorUnavailable("floor_permissions_unverified")
    except OSError:
        raise FloorUnavailable("floor_untrusted_storage_path") from None


def _check_layout(db_path: Path, ledger: Path, anchor: Path, *, existing: bool) -> None:
    if not isinstance(db_path, Path) or db_path.suffix != ".db":
        raise FloorRejected("floor_db_path_invalid")
    parent = db_path.parent
    _secure_path(parent, directory=True)
    if existing:
        _secure_path(db_path, directory=False)
    elif db_path.exists() or db_path.is_symlink():
        raise FloorRejected("floor_db_already_exists")
    try:
        resolved_parent = parent.resolve(strict=True)
        for other in (ledger, anchor):
            resolved_other = other.resolve(strict=True)
            if (resolved_parent == resolved_other
                    or resolved_other in resolved_parent.parents
                    or resolved_parent in resolved_other.parents):
                raise FloorRejected("floor_storage_not_separate")
    except OSError:
        raise FloorUnavailable("floor_untrusted_storage_path") from None


def _digest(revision: int, sequence: int, generation: int,
            head: str, previous: str | None) -> str:
    payload = json.dumps(
        [revision, sequence, generation, head, previous], separators=(",", ":"),
    ).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def _validate_floor(sequence: int, generation: int, head: str) -> None:
    if (type(sequence) is not int or not 1 <= sequence <= MAX_SEQUENCE
            or type(generation) is not int or not 0 <= generation <= MAX_SEQUENCE
            or not _valid_digest(head)):
        raise FloorRejected("floor_non_monotonic_or_invalid")


def _connect(db_path: Path, *, readonly: bool) -> sqlite3.Connection:
    # mode=ro/rw: 파일이 제거되거나 이름이 잘못되어도 DB를 자동 생성하지 않는다.
    uri = db_path.resolve(strict=True).as_uri() + ("?mode=ro" if readonly else "?mode=rw")
    connection = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=5)
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA trusted_schema=OFF")
    if not readonly:
        connection.execute("PRAGMA synchronous=FULL")
    return connection


def _read_state(connection: sqlite3.Connection) -> FloorState:
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise FloorUnavailable("floor_read_corrupt")
    rows = connection.execute(
        "SELECT revision, sequence, public_generation, head_sha256 "
        "FROM floor_state"
    ).fetchall()
    if len(rows) != 1:
        raise FloorUnavailable("floor_read_corrupt")
    revision, sequence, generation, head = rows[0]
    history = connection.execute(
        "SELECT revision, sequence, public_generation, head_sha256, "
        "previous_digest, entry_digest FROM floor_history ORDER BY revision"
    ).fetchall()
    if not history:
        raise FloorUnavailable("floor_read_corrupt")
    previous = None
    last = None
    for entry in history:
        rev, seq, gen, digest, prior, entry_digest = entry
        if (type(rev) is not int or not 1 <= rev <= MAX_SEQUENCE
                or type(seq) is not int or not 1 <= seq <= MAX_SEQUENCE
                or type(gen) is not int or not 0 <= gen <= MAX_SEQUENCE
                or not _valid_digest(digest)
                or rev != (last[0] + 1 if last else 1)
                or (last is not None
                    and (seq != last[1] + 1 or gen < last[2] or digest == last[3]))
                or prior != previous
                or entry_digest != _digest(rev, seq, gen, digest, prior)):
            raise FloorUnavailable("floor_read_corrupt")
        previous = entry_digest
        last = entry[:4]
    if rows[0] != last or revision != len(history):
        raise FloorUnavailable("floor_read_corrupt")
    return FloorState(revision, sequence, generation, head)


def initialize_sqlite_floor(db_path: Path, *, ledger: Path, anchor: Path,
                            sequence: int, public_generation: int,
                            head_sha256: str) -> None:
    """소유자가 마련한 제한 권한 폴더에 단 한 번 초기 DB를 생성한다."""
    _validate_floor(sequence, public_generation, head_sha256)
    _check_layout(db_path, ledger, anchor, existing=False)
    try:
        fd = os.open(db_path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        raise FloorUnavailable("floor_db_create_failed") from None
    else:
        os.close(fd)
    try:
        _secure_path(db_path, directory=False)
        with closing(_connect(db_path, readonly=False)) as connection, connection:
            connection.execute("PRAGMA journal_mode=DELETE")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE floor_state (revision INTEGER PRIMARY KEY CHECK(revision >= 1), "
                "sequence INTEGER NOT NULL, public_generation INTEGER NOT NULL, "
                "head_sha256 TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE floor_history (revision INTEGER PRIMARY KEY, "
                "sequence INTEGER NOT NULL UNIQUE, public_generation INTEGER NOT NULL, "
                "head_sha256 TEXT NOT NULL, previous_digest TEXT, entry_digest TEXT NOT NULL)"
            )
            connection.execute(
                "INSERT INTO floor_state VALUES (1, ?, ?, ?)",
                (sequence, public_generation, head_sha256),
            )
            connection.execute(
                "INSERT INTO floor_history VALUES (1, ?, ?, ?, NULL, ?)",
                (sequence, public_generation, head_sha256,
                 _digest(1, sequence, public_generation, head_sha256, None)),
            )
            connection.commit()
    except (sqlite3.Error, OSError):
        # 불완전한 DB는 자동 재생성하지 않는다. 명시적인 실험 경로 폐기가 필요하다.
        raise FloorUnavailable("floor_db_initialize_failed") from None


class SQLiteFloorAPI:
    """DB 원자 CAS. 객체 캐시나 삭제 시 자동 재생성은 없다."""

    def __init__(self, db_path: Path, *, ledger: Path, anchor: Path):
        self.db_path = db_path
        self.ledger = ledger
        self.anchor = anchor
        _check_layout(db_path, ledger, anchor, existing=True)

    def get(self) -> FloorState:
        _check_layout(self.db_path, self.ledger, self.anchor, existing=True)
        try:
            with closing(_connect(self.db_path, readonly=True)) as connection, connection:
                connection.execute("BEGIN")
                return _read_state(connection)
        except (sqlite3.Error, OSError, ValueError):
            raise FloorUnavailable("floor_read_unavailable") from None

    def compare_and_swap(self, expected_revision: int, *, sequence: int,
                         public_generation: int, head_sha256: str) -> FloorState:
        _check_layout(self.db_path, self.ledger, self.anchor, existing=True)
        try:
            with closing(_connect(self.db_path, readonly=False)) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                current = _read_state(connection)
                if type(expected_revision) is not int or expected_revision != current.revision:
                    raise FloorConflict("floor_cas_conflict")
                if current.revision >= MAX_SEQUENCE:
                    raise FloorRejected("floor_non_monotonic_or_invalid")
                _validate_floor(sequence, public_generation, head_sha256)
                if (sequence != current.sequence + 1
                        or public_generation < current.public_generation
                        or head_sha256 == current.head_sha256):
                    raise FloorRejected("floor_non_monotonic_or_invalid")
                next_state = FloorState(
                    current.revision + 1, sequence, public_generation, head_sha256,
                )
                previous = connection.execute(
                    "SELECT entry_digest FROM floor_history WHERE revision = ?",
                    (current.revision,),
                ).fetchone()[0]
                connection.execute(
                    "UPDATE floor_state SET revision=?, sequence=?, public_generation=?, "
                    "head_sha256=? WHERE revision=?",
                    (next_state.revision, next_state.sequence,
                     next_state.public_generation, next_state.head_sha256,
                     current.revision),
                )
                connection.execute(
                    "INSERT INTO floor_history VALUES (?, ?, ?, ?, ?, ?)",
                    (next_state.revision, sequence, public_generation, head_sha256,
                     previous, _digest(next_state.revision, sequence,
                                       public_generation, head_sha256, previous)),
                )
                try:
                    connection.commit()
                except sqlite3.Error:
                    raise FloorUnavailable("floor_write_result_unknown") from None
                return next_state
        except (sqlite3.Error, OSError, ValueError):
            raise FloorUnavailable("floor_write_unavailable") from None
