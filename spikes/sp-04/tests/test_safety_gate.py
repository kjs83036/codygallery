"""SP-04 로컬 발행기 실패·삭제·롤백 시 공개 게이트를 실제 HTTP로 검증한다."""

import json
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest


ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sp-03"), str(ROOT / "sp-04")]
from publisher import SyntheticPublisher
from safety_gate import SafeGallery, SafetyLedger, make_http_server


URL_A = "https://example.invalid/a"
URL_B = "https://example.invalid/b"


@pytest.fixture
def site(tmp_path):
    publisher = SyntheticPublisher(tmp_path)
    ledger = SafetyLedger(tmp_path)
    ledger.initialize()
    with make_http_server(SafeGallery(publisher, ledger)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield publisher, ledger, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=5)


def fetch(base, path="/"):
    try:
        with urlopen(base + path, timeout=3) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def seed(publisher):
    assert publisher.publish(1, [{"name": "A", "url": URL_A},
                                 {"name": "B", "url": URL_B}])


def test_emergency_block_and_safe_new_snapshot_five_checks(site):
    publisher, ledger, base = site
    seed(publisher)
    assert URL_A.encode() in fetch(base)[1]
    assert ledger.block(URL_A)
    for _ in range(5):
        assert fetch(base) == (503, b"maintenance")
        assert fetch(base, "/catalog.json") == (503, b"maintenance")
    assert publisher.publish(2, [{"name": "B", "url": URL_B}])
    for _ in range(5):
        assert URL_A.encode() not in fetch(base)[1]
        assert URL_A.encode() not in fetch(base, "/catalog.json")[1]
        assert fetch(base)[0] == 200


def test_publisher_outage_does_not_reveal_blocked_item(site):
    publisher, ledger, base = site
    seed(publisher)
    ledger.block(URL_A)
    with pytest.raises(RuntimeError, match="injected_before_activation"):
        publisher.publish(2, [{"name": "B", "url": URL_B}], fail_before_activate=True)
    for _ in range(5):
        assert fetch(base) == (503, b"maintenance")
    assert publisher.publish(3, [{"name": "B", "url": URL_B}])
    assert fetch(base)[0] == 200


def test_stale_publisher_and_old_snapshot_pointer_fail_closed(site):
    publisher, ledger, base = site
    seed(publisher)
    old_manifest = dict(publisher.active())
    ledger.block(URL_A)
    assert publisher.publish(2, [{"name": "B", "url": URL_B}])
    assert not publisher.publish(1, [{"name": "A", "url": URL_A}])
    assert fetch(base)[0] == 200
    # 백업된 이전 공개 포인터를 강제로 대입해도 독립 안전 기록이 우회 노출을 막는다.
    (publisher.root / "active.json").write_text(json.dumps(old_manifest), encoding="utf-8")
    for _ in range(5):
        assert fetch(base) == (503, b"maintenance")


def test_missing_or_corrupted_safety_state_fails_closed(site):
    publisher, ledger, base = site
    seed(publisher)
    ledger.path.write_text("{invalid", encoding="utf-8")
    assert fetch(base) == (503, b"maintenance")
    ledger.path.unlink()
    assert fetch(base) == (503, b"maintenance")
    # 신규 프로세스가 안전 상태 부재를 새 설치로 오판해 빈 차단 목록을 만들면 안 된다.
    new_ledger = SafetyLedger(publisher.root)
    with pytest.raises(ValueError, match="verified restore"):
        new_ledger.initialize()
    assert new_ledger.read() is None


def test_safety_write_error_stops_local_publication(site):
    publisher, ledger, base = site
    seed(publisher)
    with patch("safety_gate.os.replace", side_effect=OSError("simulated disk failure")):
        with pytest.raises(OSError):
            ledger.block(URL_A)
    assert ledger.force_maintenance is True
    assert fetch(base) == (503, b"maintenance")
    assert ledger.pending_path.exists()
    # 쓰기 오류로 남은 상태를 다시 시작해도 공개 복귀를 허용하지 않는다.
    restarted_ledger = SafetyLedger(publisher.root)
    assert restarted_ledger.read() is None


def test_stale_pending_flag_forces_new_instance_to_maintenance(site):
    publisher, ledger, base = site
    seed(publisher)
    ledger.pending_path.write_text("interrupted", encoding="utf-8")
    assert fetch(base) == (503, b"maintenance")
    restarted = SafetyLedger(publisher.root)
    assert restarted.read() is None
    with pytest.raises(ValueError, match="verified restore"):
        restarted.initialize()


def test_old_valid_ledger_rollback_cannot_reexpose_after_restart(site):
    publisher, ledger, base = site
    seed(publisher)
    original_ledger = ledger.path.read_text(encoding="utf-8")
    assert ledger.block(URL_A)
    assert ledger.read()["generation"] == 1
    # 활성 공개본은 차단한 URL을 여전히 포함하고, 안전 기록만 이전 정상 JSON으로 되돌린다.
    ledger.path.write_text(original_ledger, encoding="utf-8")
    restarted = SafetyLedger(publisher.root)
    assert restarted.read() is None
    with make_http_server(SafeGallery(publisher, restarted)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert fetch(f"http://127.0.0.1:{server.server_port}") == (503, b"maintenance")
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_missing_generation_anchor_denies_restart(site):
    publisher, ledger, base = site
    seed(publisher)
    ledger.anchor_path.unlink()
    restarted = SafetyLedger(publisher.root)
    assert restarted.read() is None
    with pytest.raises(ValueError, match="verified restore"):
        restarted.initialize()


def test_inflight_http_finishes_before_emergency_block_returns(site):
    publisher, ledger, base = site
    seed(publisher)
    entered = Event()
    release = Event()
    original_asset = publisher.asset

    def slow_asset(path, *, manifest=None):
        if path == "/":
            entered.set()
            if not release.wait(8):
                raise TimeoutError("test_release_missing")
        return original_asset(path, manifest=manifest)

    def block():
        return ledger.block(URL_A)

    with patch.object(publisher, "asset", side_effect=slow_asset):
        with ThreadPoolExecutor(max_workers=2) as pool:
            in_flight = pool.submit(fetch, base)
            assert entered.wait(5)
            blocking = pool.submit(block)
            assert not blocking.done()
            release.set()
            code, body = in_flight.result(timeout=10)
            assert code == 200 and URL_A.encode() in body
            assert blocking.result(timeout=10) is True
    assert fetch(base) == (503, b"maintenance")


def test_old_snapshot_direct_path_is_unavailable_on_local_gate(site):
    publisher, ledger, base = site
    seed(publisher)
    manifest = publisher.active()
    for _ in range(5):
        assert fetch(base, "/snapshots/" + manifest["snapshot_id"] + "/index.html")[0] == 404


def test_concurrent_activation_cannot_change_checked_snapshot(site):
    publisher, ledger, base = site
    seed(publisher)
    manifest = publisher.active()
    original_asset = publisher.asset

    def concurrent_publish(path, *, manifest=None):
        if path == "/catalog.json":
            # 카탈로그 검사 직전에 안전한 최신 버전이 활성화되는 경합을 재현한다.
            publisher.publish(2, [{"name": "B", "url": URL_B}])
        return original_asset(path, manifest=manifest)

    with patch.object(publisher, "asset", side_effect=concurrent_publish):
        code, body = fetch(base)
        assert code == 200 and URL_A.encode() in body
    # 다른 버전으로 나뉘어 HTML/JSON을 검사하면 안 된다.
    assert publisher.active()["version"] == 2
    assert manifest["version"] == 1
