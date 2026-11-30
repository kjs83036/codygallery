"""SP-03 로컬 HTTP로 발행 전·후와 실패·경합 불변식을 검증한다."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from publisher import SyntheticPublisher, make_http_server


def item(name: str, suffix: str, **kwargs) -> dict:
    return {"name": name, "url": "https://example.invalid/" + suffix, **kwargs}


@pytest.fixture
def published(tmp_path):
    store = SyntheticPublisher(tmp_path)
    with make_http_server(store) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield store, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=5)


def fetch(base: str, path: str = "/") -> tuple[int, bytes]:
    try:
        with urlopen(base + path, timeout=3) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def test_activation_and_public_http_respond_after_publish(published):
    store, base = published
    assert fetch(base) == (503, b"maintenance")
    assert store.publish(1, [item("첫 작품", "a")])
    code, html = fetch(base)
    assert code == 200 and "첫 작품".encode() in html
    assert store.active()["version"] == 1
    assert json.loads(fetch(base, "/catalog.json")[1])[0]["name"] == "첫 작품"


def test_injected_publish_failure_keeps_previous_public_version(published):
    store, base = published
    assert store.publish(1, [item("safe", "old")])
    before = fetch(base)
    with pytest.raises(RuntimeError, match="injected_before_activation"):
        store.publish(2, [item("new", "new")], fail_before_activate=True)
    assert fetch(base) == before
    assert store.active()["version"] == 1
    assert len(list((store.root / "snapshots").iterdir())) == 1


def test_old_publish_job_cannot_roll_back_new_version(published):
    store, base = published
    assert store.publish(2, [item("new", "new")])
    assert not store.publish(1, [item("old", "old")])
    assert b"new" in fetch(base)[1] and b"old" not in fetch(base)[1]


def test_concurrent_publish_monotonic_and_snapshot_coherent(published):
    store, base = published
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(lambda version: store.publish(version, [item(f"v{version}", str(version))]),
                      range(1, 21)))
    assert store.active()["version"] == 20
    code, html = fetch(base)
    catalog = json.loads(fetch(base, "/catalog.json")[1])
    assert code == 200 and b"v20" in html and catalog[0]["name"] == "v20"


def test_unpublished_fields_and_html_script_not_exposed(published):
    store, base = published
    assert store.publish(1, [
        item("<script>alert(1)</script>", "safe", secret="private-only"),
        item("hidden", "secret", visible=False),
    ])
    html = fetch(base)[1]
    catalog = fetch(base, "/catalog.json")[1]
    assert b"<script>" not in html and b"&lt;script&gt;" in html
    assert b' rel="noopener noreferrer"' in html
    assert b"private-only" not in html + catalog and b"hidden" not in html + catalog
    assert fetch(base, "/snapshots/v1/index.html")[0] == 404


def test_public_asset_hash_mismatch_fails_closed(published):
    store, base = published
    assert store.publish(1, [item("safe", "a")])
    manifest = store.active()
    html_path = store.root / "snapshots" / manifest["snapshot_id"] / "index.html"
    html_path.write_bytes(b"tampered")
    assert fetch(base) == (503, b"maintenance")


def test_corrupted_active_manifest_fails_closed(published):
    store, base = published
    assert store.publish(1, [item("safe", "a")])
    (store.root / "active.json").write_text('{"version":1,"snapshot_id":"../../private"}', encoding="utf-8")
    assert fetch(base) == (503, b"maintenance")
    with pytest.raises(RuntimeError, match="invalid_active_manifest"):
        store.publish(2, [item("new", "b")])


@pytest.mark.parametrize("version", [True, False, "2", 2.5, 0, -1])
def test_invalid_version_rejected_without_poisoning_active_state(published, version):
    store, base = published
    with pytest.raises(ValueError, match="positive integer version"):
        store.publish(version, [item("bad", "bad")])
    assert store.active() is None
    assert store.publish(1, [item("safe", "a")])
    assert fetch(base)[0] == 200


def test_two_independent_processes_cannot_roll_back_version(tmp_path):
    code = (
        "import sys;from pathlib import Path;"
        "sys.path.insert(0,sys.argv[1]);"
        "from publisher import SyntheticPublisher;"
        "store=SyntheticPublisher(Path(sys.argv[2]));"
        "n=int(sys.argv[3]);"
        "store.publish(n,[{'name':str(n),'url':'https://example.invalid/a'}])"
    )
    module_dir = str(Path(__file__).resolve().parents[1])
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(subprocess.run,
                               [sys.executable, "-c", code, module_dir, str(tmp_path), str(n)],
                               capture_output=True, timeout=10)
                   for n in (2, 3)]
        results = [future.result(timeout=12) for future in futures]
    assert all(result.returncode == 0 for result in results)
    assert SyntheticPublisher(tmp_path).active()["version"] == 3


def test_uncertain_local_lock_fails_closed(tmp_path, monkeypatch):
    import publisher
    store = SyntheticPublisher(tmp_path)
    (tmp_path / ".publisher-lock").mkdir()
    monkeypatch.setattr(publisher, "FILE_LOCK_TIMEOUT_SECONDS", 0.02)
    with pytest.raises(RuntimeError, match="local_publisher_lock_unavailable"):
        store.publish(1, [item("safe", "a")])
    assert store.active() is None
