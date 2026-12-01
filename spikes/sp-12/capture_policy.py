"""SP-12 합성 캡처 예약·늦은 결과 폐기 메모리 모형. 운영 DB 모델이 아니다."""

from __future__ import annotations

from dataclasses import dataclass, replace
from threading import Lock
from uuid import uuid4


AUTO_SECONDS = 7 * 24 * 60 * 60
MANUAL_SECONDS = 24 * 60 * 60
DEFAULT_IMAGE = "static/default.svg"


class CaptureRejected(ValueError):
    """현재 정책 모형에서 예약이 거절됨."""


@dataclass(frozen=True)
class Work:
    work_id: str
    owner_id: str
    url: str
    revision: int = 0
    image_kind: str = "default"
    image_key: str = DEFAULT_IMAGE
    deleted: bool = False
    last_auto_at: int | None = None
    last_manual_at: int | None = None


@dataclass(frozen=True)
class CaptureJob:
    job_id: str
    work_id: str
    url: str
    revision: int
    mode: str


def valid_key(key: str) -> bool:
    return (isinstance(key, str) and len(key) == 69 and key.endswith(".webp")
            and all(c in "0123456789abcdef" for c in key[:-5]))


class CaptureCoordinator:
    """한 순간에 캡처 1개만 예약하고 URL·이미지 revision을 결속한다."""

    def __init__(self) -> None:
        self._works: dict[str, Work] = {}
        self._lock = Lock()
        self._active: CaptureJob | None = None

    def create(self, work_id: str, owner_id: str, url: str) -> Work:
        if not all(isinstance(value, str) and value for value in (work_id, owner_id, url)):
            raise ValueError("합성 작품 식별자와 URL이 필요하다")
        with self._lock:
            if work_id in self._works:
                raise ValueError("작품 ID 중복")
            work = Work(work_id, owner_id, url)
            self._works[work_id] = work
            return work

    def get(self, work_id: str) -> Work:
        with self._lock:
            return self._works[work_id]

    def update(self, work_id: str, *, url: str | None = None,
               upload: str | None = None, remove_image: bool = False,
               delete: bool = False) -> Work:
        if sum((url is not None, upload is not None, remove_image, delete)) != 1:
            raise ValueError("하나의 변경 작업만 허용")
        with self._lock:
            work = self._works[work_id]
            if work.deleted:
                raise CaptureRejected("deleted")
            if delete:
                result = replace(work, revision=work.revision + 1, deleted=True,
                                 image_kind="default", image_key=DEFAULT_IMAGE)
            elif url is not None:
                if not url or url == work.url:
                    raise CaptureRejected("unchanged_url")
                result = replace(work, revision=work.revision + 1, url=url,
                                 image_kind="default", image_key=DEFAULT_IMAGE,
                                 last_auto_at=None)
            elif upload is not None:
                if not valid_key(upload):
                    raise ValueError("해시 WebP 키만 허용")
                result = replace(work, revision=work.revision + 1,
                                 image_kind="upload", image_key=upload)
            else:
                result = replace(work, revision=work.revision + 1,
                                 image_kind="default", image_key=DEFAULT_IMAGE)
            self._works[work_id] = result
            return result

    def reserve(self, work_id: str, *, mode: str, now: int,
                actor_id: str | None = None) -> CaptureJob:
        """시간은 호출자가 검증한 Unix 초. 실패한 예약은 간격을 소모하지 않는다."""
        if mode not in {"auto", "manual"} or not isinstance(now, int) or now < 0:
            raise ValueError("예약 모드 또는 시각 오류")
        with self._lock:
            work = self._works[work_id]
            if work.deleted or work.image_kind == "upload":
                raise CaptureRejected("not_eligible")
            if mode == "manual" and actor_id != work.owner_id:
                raise CaptureRejected("not_owner")
            last = work.last_auto_at if mode == "auto" else work.last_manual_at
            interval = AUTO_SECONDS if mode == "auto" else MANUAL_SECONDS
            if last is not None and now < last + interval:
                raise CaptureRejected("interval_not_reached")
            if self._active is not None:
                raise CaptureRejected("concurrency_limit")
            job = CaptureJob(uuid4().hex, work_id, work.url, work.revision, mode)
            self._works[work_id] = replace(
                work, **({"last_auto_at": now} if mode == "auto" else {"last_manual_at": now}))
            self._active = job
            return job

    def finish(self, job: CaptureJob, *, result_key: str | None) -> bool:
        """유효한 결과만 반영. 낡은 작업/실패는 기존 이미지를 유지한다."""
        with self._lock:
            if self._active != job:
                raise CaptureRejected("unknown_or_finished_job")
            self._active = None
            work = self._works[job.work_id]
            if (not valid_key(result_key) or work.deleted or work.image_kind == "upload"
                    or work.revision != job.revision or work.url != job.url):
                return False
            self._works[job.work_id] = replace(work, revision=work.revision + 1,
                                               image_kind="capture", image_key=result_key)
            return True

    def has_active(self) -> bool:
        with self._lock:
            return self._active is not None
