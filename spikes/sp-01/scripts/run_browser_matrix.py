"""추천/수강생 페이지의 동일한 로컬 측정 조건을 반복한다."""
import argparse
import subprocess
import sys
from pathlib import Path
from local_static import ROOT, static_server

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--count", type=int, default=30)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("count must be positive")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    conditions = [(page, route, mobile, warm)
                  for page, route in (("featured", "/"), ("student", "/gallery/"))
                  for mobile in (False, True) for warm in (False, True)]
    with static_server() as base:
        for page, route, mobile, warm in conditions:
            label = f"{page}-{'mobile' if mobile else 'pc'}-{'warm' if warm else 'cold'}"
            print(label, flush=True)
            command = [sys.executable, str(ROOT / "scripts/measure_browser.py"), base+route,
                       "--output", str(out / (label+".csv")), "--label", label,
                       "--count", str(args.count)]
            if mobile:
                command.append("--mobile")
            if warm:
                command.append("--warm")
            subprocess.run(command, check=True, cwd=ROOT)

if __name__ == "__main__":
    main()
