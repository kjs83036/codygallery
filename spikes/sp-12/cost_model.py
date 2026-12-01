"""SP-12 합성 PNG 실측값으로 예약 건수·전송량만 비교한다(요금 추정 아님)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


def scenarios(bytes_per_image: int) -> list[dict]:
    if not isinstance(bytes_per_image, int) or bytes_per_image <= 0:
        raise ValueError("실측 이미지 바이트가 필요하다")
    result = []
    for works in (25, 100, 1000):
        for manual_per_day in (0, 5, 20, 100):
            daily_jobs = works / 7 + manual_per_day
            result.append({
                "works": works, "manual_per_day_assumption": manual_per_day,
                "auto_jobs_per_seven_days": works,
                "avg_daily_capture_jobs": round(daily_jobs, 3),
                "avg_daily_png_bytes": round(bytes_per_image * daily_jobs),
                "avg_daily_png_mib": round(bytes_per_image * daily_jobs / 1048576, 3),
            })
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser-result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("기존 증거를 덮어쓰지 않는다")
    source = json.loads(args.browser_result.read_text(encoding="utf-8"))
    if source.get("status") != "PASS" or source.get("screenshot_bytes", 0) <= 0:
        raise ValueError("유효한 소유 합성 브라우저 결과가 필요하다")
    output = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": str(args.browser_result.as_posix()),
        "fixture_screenshot_bytes": source["screenshot_bytes"],
        "scenarios": scenarios(source["screenshot_bytes"]),
        "limits": "자동 대상 각 7일에 1회, 수동 요청량/일 0·5·20·100건 가정. 이미지 PNG 용량만 계산",
        "not_included": "실제 사이트별 페이지 전송·브라우저 CPU/RAM·실패 재시도·저장 복제·CDN·로그·클라우드 금액/무료 한도",
        "cost_gate": "NOT_RUN (실제 공급자 요금·실행 환경 미검증)",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"scenarios={len(output['scenarios'])} output={args.output}")


if __name__ == "__main__":
    main()
