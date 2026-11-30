"""SP-08 08-B의 이미지 참조 우선순위·늦은 작업 방지용 메모리 모형."""

from dataclasses import dataclass


DEFAULT_IMAGE = "static/default.svg"


@dataclass(frozen=True)
class ImageReference:
    revision: int = 0
    kind: str = "default"
    key: str = DEFAULT_IMAGE
    deleted: bool = False

    @staticmethod
    def _checked_key(key: str) -> str:
        if (not isinstance(key, str) or not key.endswith(".webp") or len(key) != 69
                or any(ch not in "0123456789abcdef" for ch in key[:-5])):
            raise ValueError("처리된 이미지 참조만 허용")
        return key

    def upload(self, key: str) -> "ImageReference":
        if self.deleted:
            raise ValueError("삭제된 작품")
        return ImageReference(self.revision + 1, "upload", self._checked_key(key))

    def capture(self, key: str, expected_revision: int) -> "ImageReference":
        if self.deleted or self.kind == "upload" or expected_revision != self.revision:
            return self
        return ImageReference(self.revision + 1, "capture", self._checked_key(key))

    def remove(self) -> "ImageReference":
        if self.deleted:
            raise ValueError("삭제된 작품")
        return ImageReference(self.revision + 1, "default", DEFAULT_IMAGE)

    def delete(self) -> "ImageReference":
        return ImageReference(self.revision + 1, "default", DEFAULT_IMAGE, deleted=True)


def published_reference(backup: ImageReference, latest: ImageReference) -> str | None:
    """최신 신뢰 상태와 백업이 불일치하면 공개를 중지한다(실제 복원 정책은 SP-09)."""
    if latest.deleted or backup != latest:
        return None
    return backup.key
