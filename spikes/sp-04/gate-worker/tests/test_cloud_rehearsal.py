"""실제 Worker 응답의 경로별 정확 바이트와 세대 검증 회귀."""

from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_cloud_rehearsal as probe
import verify_readonly


def test_safe_catalog_is_empty_but_exact_expected_hash():
    body = probe.expected_body("v2", "/catalog.json")
    assert body == b'{"version":"v2","items":[]}'
    assert probe.SAFE not in body


def test_exact_fixture_hash_and_no_store_required(monkeypatch):
    def fake_call(path, *, nonce=None):
        body = probe.expected_body("v2", path)
        return {
            "path": path, "status": 200, "body_sha256": sha256(body).hexdigest(),
            "body_bytes": len(body), "old_marker": False,
            "safe_marker": probe.SAFE in body,
            "cache_control": "no-store, max-age=0", "generation": "5", "colo": "ICN",
        }

    monkeypatch.setattr(probe, "call", fake_call)
    samples = []
    assert probe.check_phase("v2", 200, samples)["pass"]
    assert len(samples) == 20


def test_wrong_catalog_sha_must_fail(monkeypatch):
    def fake_call(path, *, nonce=None):
        body = probe.expected_body("v2", path)
        return {
            "status": 200, "body_sha256": sha256(body + b"x").hexdigest(),
            "body_bytes": len(body) + 1, "old_marker": False,
            "safe_marker": probe.SAFE in body,
            "cache_control": "no-store", "generation": "5",
        }

    monkeypatch.setattr(probe, "call", fake_call)
    assert not probe.check_phase("v2", 200, [])["pass"]


def test_separate_runner_rejects_stale_generation(monkeypatch, tmp_path):
    monkeypatch.setattr(verify_readonly, "check_phase", lambda name, status, items: (
        items.extend([{"generation": "3", "colo": "SEA"}]),
        {"case": name, "pass": True, "passed": 20, "total": 20},
    )[1])
    result = verify_readonly.run(tmp_path / "report", 5)
    assert result["status"] == "FAIL"


def test_retry_auth_only_when_initial_403(monkeypatch):
    calls = []
    monkeypatch.setattr(probe.time, "sleep", lambda _: None)

    def simulated(secret, generation, mode):
        calls.append(generation)
        return {"status": 403 if len(calls) < 3 else 200}

    monkeypatch.setattr(probe, "update", simulated)
    result = probe.update_after_secret_rotation("synthetic", 3, "blocked")
    assert result["status"] == 200
    assert result["auth_propagation_attempts"] == 3
