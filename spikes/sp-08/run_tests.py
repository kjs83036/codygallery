"""unittest 결과를 임의 가공 없이 구조화된 합성 증거로 저장한다."""

import argparse
import io
import json
import platform
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

from PIL import __version__ as pillow_version


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.discover(start_dir=str(ROOT / "tests"))
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    summary = {"run_at_utc": datetime.now(timezone.utc).isoformat(),
               "environment": {"python": platform.python_version(), "pillow": pillow_version},
               "tests_run": result.testsRun, "passed": result.testsRun - len(result.failures) - len(result.errors)
               - len(result.skipped), "failed": len(result.failures), "errors": len(result.errors),
               "skipped": len(result.skipped), "status": "PASS" if result.wasSuccessful() else "FAIL"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.output.with_name("unittest.txt").write_text(stream.getvalue(), encoding="utf-8")
    print(f"tests={result.testsRun} failed={len(result.failures)} errors={len(result.errors)} skipped={len(result.skipped)}")
    if not result.wasSuccessful():
        sys.exit(1)


if __name__ == "__main__":
    main()
