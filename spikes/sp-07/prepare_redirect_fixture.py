"""SP-07 실제 리다이렉트 Pages 합성 fixture 생성기.

리다이렉트 규칙·안전 JSON은 버전 관리하고, 1MiB+ 파일만 출력 폴더에 생성한다.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil


SOURCE = Path(__file__).resolve().parent / "fixtures" / "redirect-001"
BIG_BYTES = 1024 * 1024 + 1


def prepare(output: Path) -> None:
    if output.exists():
        raise ValueError("output_already_exists")
    output.mkdir(parents=True)
    for name in ("_redirects", "safe-ok.json"):
        shutil.copyfile(SOURCE / name, output / name)
    (output / "large.txt").write_bytes(b"X" * BIG_BYTES)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.output)
    print(f"prepared_synthetic_redirect_fixture bytes={BIG_BYTES}")
