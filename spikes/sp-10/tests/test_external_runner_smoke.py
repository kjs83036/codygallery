"""10-D 별도 Ubuntu Runner 스모크의 기준 바이트·증거·권한 경계 회귀."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_external_runner_smoke as runner


WORKFLOW = (
    Path(__file__).resolve().parents[3]
    / ".github/workflows/sp10-external-monitor-readonly.yml"
)


def _child_result(pid, count, *, healthy=True, status=200):
    return subprocess.CompletedProcess(
        args=[], returncode=0, stdout=json.dumps({
            "pid": pid,
            "samples": [{
                "checked_at_utc": f"2026-12-01T00:00:0{index}+00:00",
                "duration_ms": 120.0,
                "probe": {"url": runner.CANONICAL_URL, "status": status,
                          "healthy": healthy, "sha256": runner.PINNED_SHA256,
                          "reason": "ok" if healthy else "http_status"},
                "transition": "healthy" if healthy else "incident",
                "notify": not healthy,
                "sink": "none" if healthy else "sqlite_simulated_ack",
            } for index in range(count)],
        }), stderr="",
    )


def test_fixture_pin_matches_current_published_candidate():
    assert sha256(runner.FIXTURE.read_bytes()).hexdigest() == runner.PINNED_SHA256


def test_three_successful_gets_in_two_child_processes_write_raw_evidence(tmp_path):
    commands = []
    responses = iter((_child_result(201, 2), _child_result(202, 1)))

    def child(command, **kwargs):
        commands.append((command, kwargs))
        return next(responses)

    output = tmp_path / "out"
    result = runner.run(output, child_runner=child)

    assert result["status"] == "PASS"
    assert result["https_probes"] == 3
    assert all(check["pass"] for check in result["checks"])
    assert result["journal_entries"] == 0
    assert result["actual_discord_delivery"] == "NOT_RUN"
    assert len(commands) == 2
    assert [cmd[0][cmd[0].index("--count") + 1] for cmd in commands] == ["2", "1"]
    assert all(runner.CANONICAL_URL in cmd[0] for cmd in commands)
    assert all("--interval-ms" in cmd[0] for cmd in commands)
    assert json.loads((output / "result.json").read_text(encoding="utf-8"))["status"] == "PASS"
    assert json.loads((output / "journal.json").read_text(encoding="utf-8")) == []
    with (output / "samples.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert all(row["sha256"] == runner.PINNED_SHA256 for row in rows)


def test_degraded_remote_status_is_fail_and_still_preserves_samples(tmp_path):
    responses = iter((_child_result(201, 2, healthy=False, status=503),
                      _child_result(202, 1, healthy=False, status=503)))
    output = tmp_path / "degraded"
    result = runner.run(output, child_runner=lambda *_args, **_kw: next(responses))
    assert result["status"] == "FAIL"
    assert result["https_probes"] == 3
    assert any(not row["pass"] for row in result["checks"])
    with (output / "samples.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3 and {row["http_status"] for row in rows} == {"503"}


def test_child_exception_still_writes_failure_artifacts(tmp_path):
    def child(_command, **_kwargs):
        raise subprocess.TimeoutExpired(cmd=["worker"], timeout=45)

    output = tmp_path / "timeout"
    result = runner.run(output, child_runner=child)
    assert result["status"] == "FAIL"
    assert result["failures"] == ["worker_1_TimeoutExpired"]
    assert result["https_probes"] == 0
    assert (output / "result.json").exists()
    assert (output / "samples.csv").exists()


def test_changed_source_fixture_blocks_remote_network_before_execution(tmp_path):
    changed = tmp_path / "changed.html"
    changed.write_bytes(b"unexpected-publish")

    def unexpected_child(*_args, **_kwargs):
        raise AssertionError("unexpected_remote_network")

    result = runner.run(tmp_path / "blocked", fixture_path=changed,
                        child_runner=unexpected_child)
    assert result["status"] == "FAIL"
    assert result["failures"] == ["repository_fixture_digest_changed"]
    assert result["https_probes"] == 0


def test_workflow_manual_and_scheduled_main_readonly_with_unconditional_raw_artifact():
    source = WORKFLOW.read_text(encoding="utf-8")
    assert "on:\n  workflow_dispatch:\n  schedule:\n    - cron: \"27,57 * * * *\"\n" in source
    assert "    if: github.ref == 'refs/heads/main'" in source
    assert "runs-on: ubuntu-latest" in source
    assert "permissions:\n  contents: read" in source
    assert "persist-credentials: false" in source
    assert "run_external_runner_smoke.py" in source
    assert "if: always()" in source
    assert "actions/upload-artifact@v4" in source
    assert "if-no-files-found: error" in source
    for forbidden in (
        "secrets.", "environment:", "contents: write", "id-token: write",
        "  push:", "wrangler", "discord", "curl -x", "git push",
    ):
        assert forbidden not in source.lower()
