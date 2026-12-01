"""합성 이미지를 격리된 자식 프로세스에서 처리하고 네이티브 포함 RSS를 관찰한다."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from threading import Barrier
import time
from datetime import datetime, timezone

from PIL import Image, __version__ as pillow_version

from process_image import process_image


def memory_bytes() -> tuple[int, int, str]:
    """현재 및 프로세스 생존기간 최대 RSS를 같은 단위(바이트)로 반환한다."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),
                                         ctypes.byref(counters), counters.cb):
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo 실패")
        return counters.WorkingSetSize, counters.PeakWorkingSetSize, "Windows WorkingSet"

    if sys.platform.startswith("linux"):
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024, peak, "Linux RSS"
    raise RuntimeError("해당 실행 환경의 RSS 측정을 지원하지 않는다")


def run_worker(count: int) -> dict:
    # 파일·웹 요청 없음. 내부 코드가 디코딩하도록 4MP 미만의 작은 JPEG를 만든다.
    image = Image.new("RGB", (2048, 2048), (21, 78, 166))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=87)
    source = buffer.getvalue()
    del image, buffer
    baseline_rss, baseline_peak, kind = memory_bytes()
    start_gate = Barrier(count)

    def convert():
        start_gate.wait(timeout=10)
        return process_image(source, "synthetic.jpg", size=(960, 540), quality=85)

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=count) as pool:
        outputs = list(pool.map(lambda _: convert(), range(count)))
    wall_ms = (time.perf_counter() - started) * 1000
    final_rss, peak_rss, _ = memory_bytes()
    digests = {output.sha256 for output in outputs}
    if len(digests) != 1 or any(output.width != 960 for output in outputs):
        raise AssertionError("동시 변환의 일관된 출력 실패")
    return {"workers": count, "source_bytes": len(source), "source_pixels": 2048 * 2048,
            "output_bytes": len(outputs[0].content), "output_sha256": outputs[0].sha256,
            "baseline_rss_bytes": baseline_rss, "baseline_peak_rss_bytes": baseline_peak,
            "peak_rss_bytes": peak_rss, "final_rss_bytes": final_rss,
            "wall_ms": round(wall_ms, 3), "rss_source": kind, "same_output": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--worker", type=int, choices=(1, 2))
    args = parser.parse_args()
    if args.worker is not None:
        print(json.dumps(run_worker(args.worker), ensure_ascii=False))
        return
    if args.output is None:
        parser.error("--output이 필요하다")
    samples = []
    for count in (1, 2):
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", str(count)],
            capture_output=True, text=True, encoding="utf-8", timeout=60, check=True,
        )
        samples.append(json.loads(result.stdout))
    if len({sample["output_sha256"] for sample in samples}) != 1:
        raise AssertionError("단일·동시 처리 결과 해시 불일치")
    report = {"run_at_utc": datetime.now(timezone.utc).isoformat(),
              "environment": {"python": platform.python_version(), "platform": platform.platform(),
                              "pillow": pillow_version},
              "scope": "합성 JPEG, 별도 자식 프로세스 단일·2개 동시 변환, 네트워크/클라우드 없음",
              "status": "PASS", "samples": samples,
              "limit_note": "RSS 실측은 메모리 상한 강제나 운영 다중 사용자 안정성 증명이 아니다"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError("기존 증거를 덮어쓰지 않는다")
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"memory samples={len(samples)} output={args.output}")


if __name__ == "__main__":
    main()
