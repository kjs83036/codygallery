"""별도 네트워크에서 격리 Worker V2/최신 세대만 읽기 전용으로 검증한다."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from run_cloud_rehearsal import check_phase


def run(output: Path, expected_generation: int) -> dict:
    if output.exists() or expected_generation != 5:
        raise ValueError("new_output_and_fixed_generation_required")
    samples: list[dict] = []
    phase = check_phase("v2", 200, samples)
    generation_stable = all(sample.get("generation") == str(expected_generation)
                            for sample in samples)
    colos = sorted({sample.get("colo", "") for sample in samples})
    result = {
        "scope": "Cloudflare isolated synthetic Worker; read-only public HTTPS",
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "expected_generation": expected_generation,
        "phase": phase,
        "generation_stable": generation_stable,
        "colos": colos,
        "samples": samples,
        "control_transition_executed": False,
        "real_discord_and_public_app": "NOT_RUN",
        "status": "PASS" if phase["pass"] and generation_stable else "FAIL",
    }
    output.mkdir(parents=True)
    (output / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    print(json.dumps({"status": result["status"], "passed": phase["passed"],
                      "total": phase["total"], "colos": colos}, ensure_ascii=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-generation", type=int, required=True)
    options = parser.parse_args()
    done = run(options.output, options.expected_generation)
    raise SystemExit(0 if done["status"] == "PASS" else 2)
