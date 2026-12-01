"""SP-10 10-D GitHub Ubuntu Runner의 공개 합성 Pages 읽기 전용 스모크.

각 작업은 일회성이다. 실제 Discord 전달이나 클라우드 자원 변경 없이
기존 외부 감지 실행기를 별도 Python 프로세스로 실행하고 증거를 보관한다.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from durable_alert_journal import DurableAlertJournal
from ops_monitor import validate_monitor_url


CANONICAL_URL = "https://codygallery-sp10-20261130a.pages.dev/"
PINNED_SHA256 = "1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd"
FIXTURE = Path(__file__).resolve().parent / "evidence/pages-ci-deploy-001/candidate/index.html"
WORKER = Path(__file__).resolve().parent / "run_external_durable_probe.py"
SAMPLE_FIELDS = (
    "process", "pid", "checked_at_utc", "duration_ms", "url", "http_status",
    "healthy", "sha256", "reason", "transition", "notify", "sink",
)


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_artifacts(output: Path, result: dict, samples: list[dict], history: list[dict]) -> None:
    (output / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    (output / "journal.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    with (output / "samples.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=SAMPLE_FIELDS)
        writer.writeheader()
        writer.writerows(samples)


def run(
    output: Path, *, child_runner=subprocess.run,
    fixture_path: Path = FIXTURE,
) -> dict:
    """3회 GET(2회 반복 + 재시작 1회)을 증거화하고 한 번이라도 실패하면 FAIL."""
    if output.exists():
        raise FileExistsError("monitor_evidence_path_exists")
    validate_monitor_url(CANONICAL_URL)
    output.mkdir(parents=True)
    db = output / "monitor.sqlite3"
    started = _utc()
    fixture_digest = sha256(Path(fixture_path).read_bytes()).hexdigest()

    samples: list[dict] = []
    workers: list[dict] = []
    failures: list[str] = []
    if fixture_digest != PINNED_SHA256:
        failures.append("repository_fixture_digest_changed")
    else:
        for index, count in enumerate((2, 1), start=1):
            cmd = [
                sys.executable, str(WORKER), "--worker", "--db", str(db),
                "--url", CANONICAL_URL, "--key", "runner-canonical",
                "--expected-sha256", PINNED_SHA256,
                "--count", str(count), "--interval-ms", "250",
            ]
            try:
                completed = child_runner(
                    cmd, capture_output=True, text=True, timeout=45, check=False,
                )
                if completed.returncode:
                    failures.append(f"worker_{index}_exit_{completed.returncode}")
                    break
                worker = json.loads(completed.stdout)
                workers.append({"process": index, "pid": worker["pid"],
                                "samples": len(worker["samples"])})
                for item in worker["samples"]:
                    probe = item["probe"]
                    samples.append({
                        "process": index, "pid": worker["pid"],
                        "checked_at_utc": item["checked_at_utc"],
                        "duration_ms": item["duration_ms"],
                        "url": probe["url"], "http_status": probe["status"],
                        "healthy": probe["healthy"], "sha256": probe["sha256"],
                        "reason": probe["reason"], "transition": item["transition"],
                        "notify": item["notify"], "sink": item["sink"],
                    })
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
                failures.append(f"worker_{index}_{type(exc).__name__}")
                break

    journal = DurableAlertJournal(db).history() if db.exists() else []
    checks = [
        {"case": "pinned_fixture_digest", "pass": fixture_digest == PINNED_SHA256},
        {"case": "independent_process_restart", "pass":
         len(workers) == 2 and workers[0]["pid"] != workers[1]["pid"]},
        {"case": "three_actual_https_checks", "pass":
         len(samples) == 3 and [worker["samples"] for worker in workers] == [2, 1]},
        {"case": "all_200_and_expected_body_digest", "pass": len(samples) == 3 and all(
            item["url"] == CANONICAL_URL and item["http_status"] == 200
            and item["healthy"] and item["sha256"] == PINNED_SHA256
            for item in samples
        )},
        {"case": "healthy_needs_no_alert", "pass": len(samples) == 3
         and all(not item["notify"] for item in samples)
         and len(journal) == 0},
    ]
    result = {
        "started_at_utc": started,
        "completed_at_utc": _utc(),
        "scope": "SP-10 전용 Pages 공개 canonical 단발성 읽기 전용 HTTP/SHA 감지",
        "canonical_url": CANONICAL_URL,
        "expected_sha256": PINNED_SHA256,
        "fixture_sha256": fixture_digest,
        "github_run_id": os.environ.get("GITHUB_RUN_ID"),
        "github_sha": os.environ.get("GITHUB_SHA"),
        "runner_os": os.environ.get("RUNNER_OS"),
        "workers": workers,
        "https_probes": len(samples),
        "journal_entries": len(journal),
        "checks": checks,
        "failures": failures,
        "actual_cloud_app_off": "NOT_RUN",
        "actual_discord_delivery": "NOT_RUN",
        "continuous_scheduler": "NOT_RUN",
        "off_host_journal": "NOT_RUN",
        "status": "PASS" if not failures and all(check["pass"] for check in checks) else "FAIL",
    }
    _write_artifacts(output, result, samples, journal)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.output)
    print(json.dumps({
        "status": report["status"],
        "passed": sum(check["pass"] for check in report["checks"]),
        "total": len(report["checks"]),
        "https_probes": report["https_probes"],
        "workers": len(report["workers"]),
        "failures": report["failures"],
    }, ensure_ascii=False))
    raise SystemExit(0 if report["status"] == "PASS" else 2)
