"""외부 네트워크 없이 고정 합성 JPEG/PNG/WebP의 WebP 후보 용량·시간 측정."""

import argparse
import hashlib
import io
import json
import platform
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, features, __version__ as pillow_version

from process_image import process_image


def make_fixture() -> Image.Image:
    width, height = 960, 540
    # 고정 규칙의 다색 이미지. 특정 실사진의 시각적 화질을 대표하지 않는다.
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            row.extend(((x * 13 + y * 7) % 256, (x * 5 ^ y * 11) % 256, (x * y // 47) % 256))
        rows.append(bytes(row))
    return Image.frombytes("RGB", (width, height), b"".join(rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    image = make_fixture()
    rows = []
    for fmt, suffix in (("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")):
        buffer = io.BytesIO()
        image.save(buffer, format=fmt)
        data = buffer.getvalue()
        for size in ((640, 360), (960, 540)):
            for quality in (70, 85):
                tracemalloc.start()
                cpu_start = time.process_time()
                wall_start = time.perf_counter()
                result = process_image(data, f"fixture.{suffix}", size=size, quality=quality)
                wall_ms = (time.perf_counter() - wall_start) * 1000
                cpu_ms = (time.process_time() - cpu_start) * 1000
                _, python_heap_peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                rows.append({"format": fmt, "source_sha256": hashlib.sha256(data).hexdigest(),
                             "source_bytes": len(data), "target": list(size), "quality": quality,
                             "output_sha256": result.sha256, "output_bytes": len(result.content),
                             "cpu_ms": round(cpu_ms, 3), "wall_ms": round(wall_ms, 3),
                             "python_heap_peak_bytes": python_heap_peak})
    output = {"run_at_utc": datetime.now(timezone.utc).isoformat(),
              "environment": {"python": platform.python_version(), "platform": platform.platform(),
                              "pillow": pillow_version, "webp_supported": features.check("webp")},
              "fixture": "deterministic RGB 960x540, 합성 규칙", "metrics": rows,
              "memory_note": "tracemalloc은 Python heap만 측정하며 Pillow 네이티브 메모리 제외"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"samples={len(rows)} output={args.output}")


if __name__ == "__main__":
    main()
