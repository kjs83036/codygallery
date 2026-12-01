"""SP-11 일회용 SQLite의 최근 7일 순위·24시간 중복·정리 경계."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from click_collector import ClickRejected, ClickStore, DAY, WEEK


def digest(index: int) -> str:
    return f"{index:064x}"


@pytest.fixture
def store(tmp_path):
    model = ClickStore(tmp_path / "sp11.sqlite3")
    model.add_work(work_id=1, name="기본 카드", description="소개", url="https://demo.invalid/",
                   owner="학습자", created_at=100, revision=1)
    return model


def test_24h_boundary_and_clock_reverse(store):
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=1000)
    assert not store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=1000 + DAY - 1)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=1000 + DAY)
    with pytest.raises(ClickRejected) as error:
        store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=999)
    assert error.value.status == 503
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM click_events").fetchone()[0] == 2


def test_other_visitor_work_independent(store):
    store.add_work(work_id=2, name="다른 카드", description="", url="https://other.invalid/",
                   owner="다른 학습자", created_at=101)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=2000)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(2), now=2000)
    assert store.accept(work_id=2, revision=1, visitor_digest=digest(1), now=2000)
    assert not store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=2001)


@pytest.mark.parametrize("bad", ["", "f" * 63, "F" * 64, "é" * 64, "not-a-digest", None])
def test_invalid_visitor_identity_rejected(store, bad):
    with pytest.raises(ClickRejected) as error:
        store.accept(work_id=1, revision=1, visitor_digest=bad, now=5000)
    assert error.value.status == 400


@pytest.mark.parametrize("params", [
    {"method": "GET"}, {"method": "HEAD"}, {"prefetch": True},
    {"user_activation": False}, {"now": -1}, {"now": float("nan")},
    {"revision": 0}, {"work_id": 0},
])
def test_prefetch_wrong_method_and_invalid_fields_not_counted(store, params):
    values = dict(work_id=1, revision=1, visitor_digest=digest(1), now=5000)
    values.update(params)
    with pytest.raises(ClickRejected) as error:
        store.accept(**values)
    assert error.value.status == 400
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM click_events").fetchone()[0] == 0


def test_hidden_stale_revision_and_nonexistent_denied(store):
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=5000)
    store.update_work(1, revision=2)
    for spec in ((1, 1), (2, 1)):
        with pytest.raises(ClickRejected) as error:
            store.accept(work_id=spec[0], revision=spec[1], visitor_digest=digest(2), now=5100)
        assert error.value.status == 404
    store.update_work(1, visible=False)
    with pytest.raises(ClickRejected) as error:
        store.accept(work_id=1, revision=2, visitor_digest=digest(2), now=5200)
    assert error.value.status == 404
    with pytest.raises(ClickRejected):
        store.update_work(1, revision=1)


def test_revision_change_resets_rank_not_24h_gate(store):
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=4000)
    store.update_work(1, revision=2)
    assert store.catalog(now=4010) == [
        {"id": 1, "name": "기본 카드", "description": "소개",
         "url": "https://demo.invalid/", "owner": "학습자", "origin": "수강생"}
    ]
    assert not store.accept(work_id=1, revision=2, visitor_digest=digest(1), now=4010)
    assert store.accept(work_id=1, revision=2, visitor_digest=digest(1), now=4000 + DAY)
    with store._db() as conn:
        assert [(row["revision"], row["occurred_at"]) for row in
                conn.execute("SELECT revision,occurred_at FROM click_events ORDER BY id")] == [
                    (1, 4000), (2, 4000 + DAY),
                ]


def test_same_cookie_20_concurrent_only_one_accept(store):
    barrier = threading.Barrier(20)

    def submit(_):
        barrier.wait(timeout=10)
        return store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=4500)

    with ThreadPoolExecutor(max_workers=20) as workers:
        results = list(workers.map(submit, range(20)))
    assert results.count(True) == 1 and results.count(False) == 19
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM click_events").fetchone()[0] == 1


def test_seven_day_expiry_popularity_tiebreak_and_hidden(store):
    now = 8 * DAY
    store.add_work(work_id=2, name="신규", description="검색", url="https://new.invalid/",
                   owner="학생2", created_at=200)
    store.add_work(work_id=3, name="숨김", description="", url="https://hidden.invalid/",
                   owner="학생3", created_at=300, visible=False)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=now - WEEK)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(2), now=now - WEEK + 1)
    assert store.accept(work_id=2, revision=1, visitor_digest=digest(3), now=now - WEEK + 1)
    with pytest.raises(ClickRejected) as hidden:
        store.accept(work_id=3, revision=1, visitor_digest=digest(4), now=now - WEEK + 1)
    assert hidden.value.status == 404
    assert [entry["id"] for entry in store.catalog(now=now)] == [2, 1]
    assert [entry["id"] for entry in store.catalog(now=now, sort="latest")] == [2, 1]


def test_popular_latest_search_pagination_and_privacy(store):
    store.add_work(work_id=2, name="Python 수업", description="목록", url="https://py.invalid/",
                   owner="학습자2", created_at=200)
    store.add_work(work_id=3, name="미공개", description="숨김", url="https://hidden.invalid/",
                   owner="학습자3", created_at=300, visible=False)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=DAY)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(2), now=DAY)
    assert store.accept(work_id=2, revision=1, visitor_digest=digest(3), now=DAY)
    assert [work["id"] for work in store.catalog(now=DAY + 1)] == [1, 2]
    assert [work["id"] for work in store.catalog(now=DAY + 1, sort="latest")] == [2, 1]
    assert [work["id"] for work in store.catalog(now=DAY + 1, search="PYTHON")] == [2]
    assert [work["id"] for work in store.catalog(now=DAY + 1, search="소개")] == [1]
    snapshot = store.snapshot(now=DAY + 1)
    assert snapshot["popular_ids"] == [1, 2] and snapshot["latest_ids"] == [2, 1]
    assert not any("score" in entry or "visitor" in entry or "revision" in entry
                   for entry in snapshot["works"])
    assert "click" not in str(snapshot) and digest(1) not in str(snapshot)
    with pytest.raises(ClickRejected):
        store.catalog(now=DAY + 1, sort="future")
    with pytest.raises(ClickRejected):
        store.page(now=DAY + 1, offset=-1)


@pytest.mark.parametrize("total", [0, 1, 12, 13, 25, 100, 1000])
def test_page_boundaries_no_duplicate_or_missing(tmp_path, total):
    model = ClickStore(tmp_path / f"batch-{total}.sqlite3")
    for i in range(total):
        model.add_work(work_id=i + 1, name=f"카드 {i}", description="", url=f"https://demo.invalid/{i}",
                       owner="합성", created_at=i)
    offset = 0
    ids = []
    while True:
        page = model.page(now=DAY, offset=offset)
        assert len(page["items"]) <= 12
        ids.extend(entry["id"] for entry in page["items"])
        if page["next_offset"] is None:
            break
        offset = page["next_offset"]
    assert len(ids) == len(set(ids)) == total
    assert ids == list(range(total, 0, -1))
    assert model.page(now=DAY, offset=total + 10)["items"] == []


def test_daily_aggregate_idempotent_and_retention(store):
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=3600)
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(2), now=7200)
    assert store.rollup_day(day_start=0, now=2 * DAY) == 2
    assert store.rollup_day(day_start=0, now=2 * DAY) == 2
    with store._db() as conn:
        assert conn.execute("SELECT SUM(valid_count) FROM daily_totals").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM daily_totals").fetchone()[0] == 1
    purged = store.purge_expired(now=WEEK + 7200)
    assert purged["clicks"] == 2 and purged["dedupe_keys"] == 2
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM daily_totals").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM click_events").fetchone()[0] == 0
    assert store.purge_expired(now=365 * DAY)["daily"] == 1


def test_cannot_purge_unaggregated_clicks(store):
    assert store.accept(work_id=1, revision=1, visitor_digest=digest(1), now=3600)
    with pytest.raises(ClickRejected) as error:
        store.purge_expired(now=WEEK + 3600)
    assert error.value.status == 503
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM click_events").fetchone()[0] == 1


def test_cannot_recalculate_after_evidence_expired(store):
    with pytest.raises(ClickRejected):
        store.rollup_day(day_start=0, now=8 * DAY)
