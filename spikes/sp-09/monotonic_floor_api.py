"""SP-09 외부 단조 신뢰 하한 API 계약의 순수 로컬 모형.

운영 후보 계약(실제 HTTP 서버·네트워크·원격 영속성은 구현하지 않음):

GET /v1/floors/{scope}: 인증된 최신 sequence, 공개 세대, head SHA-256,
revision을 신뢰 가능한 일관성 읽기로 반환하며 캐시를 허용하지 않는다.
POST /v1/floors/{scope}/cas: expected_revision, 다음 sequence/세대 및
정확한 checkpoint head SHA-256을 원자적으로 검증·영구 기록하고 revision을
증가시킨다. 경쟁 409, 역행/불일치 422, 장애/결과 불명 503 의미를 갖는다.

실제 외부 서비스는 전송 인증, 소유 scope 권한, 영구 선형화·불변 보존,
서버 재시작 후 복구, 중복 요청, HTTP 캐시 우회 및 장애 응답을 검증해야 한다.
이 모형의 메모리 상태는 재시작하거나 함께 rollback할 수 있으므로
trust-domain-001의 GAP_CONFIRMED를 해결하지 못한다.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
from typing import Protocol

from safety_manifest import RecoveryBlocked
from trusted_checkpoint import append, load


class FloorUnavailable(Exception):
    """서비스 조회/갱신 불가 또는 갱신 후 ACK 유실로 결과 불명."""


class FloorConflict(Exception):
    """다른 writer가 revision 선점."""


class FloorRejected(Exception):
    """단조 증가 계약 또는 요청 형식 위반."""


@dataclass(frozen=True)
class FloorState:
    revision: int
    sequence: int
    public_generation: int
    head_sha256: str


class FloorAPI(Protocol):
    def get(self) -> FloorState: ...

    def compare_and_swap(self, expected_revision: int, *, sequence: int,
                         public_generation: int, head_sha256: str) -> FloorState: ...


def _valid_digest(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


class InMemoryFloorSimulator:
    """단일 프로세스 Lock 기반 선형화 시뮬레이터. 영속·원격 불변성은 없음."""

    def __init__(self, *, sequence: int, public_generation: int, head_sha256: str):
        if (type(sequence) is not int or sequence < 1
                or type(public_generation) is not int or public_generation < 0
                or not _valid_digest(head_sha256)):
            raise FloorRejected("floor_invalid_initial_state")
        self._lock = threading.Lock()
        self._state = FloorState(1, sequence, public_generation, head_sha256)
        self.read_available = True
        self.write_available = True
        self.lose_next_write_ack = False

    def get(self) -> FloorState:
        with self._lock:
            if not self.read_available:
                raise FloorUnavailable("floor_read_unavailable")
            return self._state

    def compare_and_swap(self, expected_revision: int, *, sequence: int,
                         public_generation: int, head_sha256: str) -> FloorState:
        with self._lock:
            if not self.write_available:
                raise FloorUnavailable("floor_write_unavailable")
            current = self._state
            if type(expected_revision) is not int or expected_revision != current.revision:
                raise FloorConflict("floor_cas_conflict")
            if (type(sequence) is not int or sequence != current.sequence + 1
                    or type(public_generation) is not int
                    or public_generation < current.public_generation
                    or not _valid_digest(head_sha256)):
                raise FloorRejected("floor_non_monotonic_or_invalid")
            self._state = FloorState(
                current.revision + 1, sequence, public_generation, head_sha256,
            )
            if self.lose_next_write_ack:
                self.lose_next_write_ack = False
                raise FloorUnavailable("floor_write_result_unknown")
            return self._state


def checkpoint_sha256(anchor: Path) -> str:
    try:
        return hashlib.sha256((anchor / "head.json").read_bytes()).hexdigest()
    except OSError:
        raise RecoveryBlocked("checkpoint_missing_or_corrupt") from None


def _floor_read(api: FloorAPI) -> FloorState:
    try:
        return api.get()
    except FloorUnavailable:
        raise RecoveryBlocked("external_floor_unavailable") from None


def verified_gate(ledger: Path, anchor: Path, key: bytes, api: FloorAPI) -> FloorState:
    """한 차례의 검증에서 floor 조회 실패·이동·서명 체크포인트 후퇴를 거절.

    실제 공개 활성화의 마지막 원자성/리스·서비스 캐시 경계는 아직 없다.
    """
    before = _floor_read(api)
    record, generation = load(
        ledger, anchor, key, minimum_sequence=before.sequence,
        minimum_public_generation=before.public_generation,
    )
    if (record["sequence"] != before.sequence
            or generation != before.public_generation
            or checkpoint_sha256(anchor) != before.head_sha256):
        raise RecoveryBlocked("external_floor_checkpoint_mismatch")
    after = _floor_read(api)
    if after != before:
        raise RecoveryBlocked("external_floor_changed_during_verification")
    return before


@dataclass(frozen=True)
class StagedAdvance:
    ledger: Path
    anchor: Path
    sequence: int
    public_generation: int
    head_sha256: str


def stage_advance(ledger: Path, anchor: Path, key: bytes, current: FloorState,
                  events: list[dict], target: Path,
                  *, public_generation: int) -> StagedAdvance:
    """CAS 전 별도 합성 staging에 서명 원장 후보를 준비한다."""
    staged_ledger = target / "ledger"
    staged_anchor = target / "anchor"
    shutil.copytree(ledger, staged_ledger)
    shutil.copytree(anchor, staged_anchor)
    existing, generation = load(
        staged_ledger, staged_anchor, key,
        minimum_sequence=current.sequence,
        minimum_public_generation=current.public_generation,
    )
    if (existing["sequence"] != current.sequence
            or generation != current.public_generation
            or checkpoint_sha256(staged_anchor) != current.head_sha256):
        raise RecoveryBlocked("external_floor_checkpoint_mismatch")
    sequence = current.sequence + 1
    append(
        staged_ledger, staged_anchor, key, events=events,
        sequence=sequence, last_public_generation=public_generation,
        minimum_sequence=current.sequence,
        minimum_public_generation=current.public_generation,
    )
    return StagedAdvance(
        staged_ledger, staged_anchor, sequence, public_generation,
        checkpoint_sha256(staged_anchor),
    )


def publish_after_cas(ledger: Path, anchor: Path, api: FloorAPI,
                      staged: StagedAdvance, *, fail_after: str | None = None) -> None:
    """외부 floor 선행 CAS 후 합성 원장을 순차 게시하고 실패를 주입한다.

    같은 후보로만 재시도 가능. 파일 간 진짜 분산 트랜잭션 구현은 아니다.
    """
    current = _floor_read(api)
    if (current.sequence, current.public_generation, current.head_sha256) != (
        staged.sequence, staged.public_generation, staged.head_sha256,
    ):
        raise RecoveryBlocked("external_floor_candidate_mismatch")
    if fail_after == "floor":
        raise OSError("synthetic_failure_after_floor")

    source = staged.ledger / f"safety-{staged.sequence:012d}.json"
    target = ledger / source.name
    payload = source.read_bytes()
    if target.exists():
        if target.read_bytes() != payload:
            raise RecoveryBlocked("checkpoint_conflicting_resume")
    else:
        try:
            with target.open("xb") as stream:
                stream.write(payload)
                stream.flush()
        except OSError:
            raise RecoveryBlocked("checkpoint_storage_write_failed") from None
    if fail_after == "ledger":
        raise OSError("synthetic_failure_after_ledger")

    # 기존 checkpoint 게시 계약과 동일한 원자적 head 교체 동작을 모의한다.
    pending_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix="pending-", dir=anchor, delete=False,
        ) as stream:
            pending_path = Path(stream.name)
            stream.write((staged.anchor / "head.json").read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending_path, anchor / "head.json")
    except OSError:
        raise RecoveryBlocked("checkpoint_anchor_write_failed") from None
    finally:
        if pending_path is not None:
            pending_path.unlink(missing_ok=True)
