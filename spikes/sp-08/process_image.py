"""SP-08 합성 업로드용 이미지 디코딩·재인코딩 실험. 운영 업로드 경로가 아니다."""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFile, ImageOps, UnidentifiedImageError


MAX_UPLOAD_BYTES = 5_000_000  # TBD-08 실험 가정: 5 MB = 5,000,000 bytes
MAX_PIXELS = 16_000_000  # 잠정 후보, 최종 운영 한도 미확정
FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
OUTPUT_SIZES = {(640, 360), (960, 540)}
OUTPUT_QUALITIES = {70, 85}
ImageFile.LOAD_TRUNCATED_IMAGES = False


class InvalidImage(ValueError):
    """공개 가능한 이미지로 변환할 수 없는 입력."""


@dataclass(frozen=True)
class ProcessedImage:
    content: bytes
    source_format: str
    source_bytes: int
    source_width: int
    source_height: int
    width: int
    height: int
    quality: int

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()

    @property
    def object_key(self) -> str:
        return f"{self.sha256}.webp"


def process_image(data: bytes, filename: str, *, size=(640, 360), quality=85) -> ProcessedImage:
    """제한된 bytes만 처리하고 EXIF/텍스트를 버린 새 WebP 바이트를 반환한다."""
    if not isinstance(data, bytes) or not (1 <= len(data) <= MAX_UPLOAD_BYTES):
        raise InvalidImage("이미지는 1~5,000,000바이트여야 한다")
    if not isinstance(filename, str) or not filename or any(
        char in filename for char in ("/", "\\", ":", "\0", "\r", "\n")
    ):
        raise InvalidImage("파일명에 경로 또는 제어 문자가 포함되었다")
    suffix = Path(filename).suffix.lower()
    expected = FORMATS.get(suffix)
    if expected is None:
        raise InvalidImage("허용되지 않은 이미지 확장자")
    if size not in OUTPUT_SIZES or quality not in OUTPUT_QUALITIES:
        raise ValueError("허용된 실험 해상도와 품질만 사용한다")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                if probe.format != expected:
                    raise InvalidImage("확장자와 디코더가 식별한 형식 불일치")
                width, height = probe.size
                if width < 1 or height < 1 or width * height > MAX_PIXELS:
                    raise InvalidImage("원본 이미지 픽셀 상한 초과")
                if getattr(probe, "n_frames", 1) != 1:
                    raise InvalidImage("애니메이션·다중 프레임은 지원하지 않는다")
                probe.verify()

            with Image.open(io.BytesIO(data)) as decoded:
                decoded.load()
                # EXIF 회전만 적용하고 원본 메타데이터와 알파는 출력에 복사하지 않는다.
                upright = ImageOps.exif_transpose(decoded)
                if upright.mode == "RGBA" or "transparency" in upright.info:
                    rgba = upright.convert("RGBA")
                    rgb = Image.new("RGB", rgba.size, "white")
                    rgb.paste(rgba, mask=rgba.getchannel("A"))
                else:
                    rgb = upright.convert("RGB")
                # 가운데 크롭은 16:9 카드 대표 이미지용 후보 정책이다.
                card = ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS)
                out = io.BytesIO()
                card.save(out, format="WEBP", quality=quality, method=4)
                return ProcessedImage(
                    content=out.getvalue(), source_format=expected, source_bytes=len(data),
                    source_width=width, source_height=height, width=size[0],
                    height=size[1], quality=quality,
                )
    except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning,
            UnidentifiedImageError) as exc:
        if isinstance(exc, InvalidImage):
            raise
        raise InvalidImage("이미지 디코딩 또는 재인코딩 실패") from exc


def save_object(image: ProcessedImage, directory: Path) -> Path:
    """호출자가 정한 디렉터리 안에 내용 해시 이름으로 원자적으로 저장한다."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if directory.is_symlink():
        raise InvalidImage("출력 디렉터리 심볼릭 링크는 사용할 수 없다")
    destination = directory / image.object_key
    fd, temporary = tempfile.mkstemp(prefix=".sp08-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(image.content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination
