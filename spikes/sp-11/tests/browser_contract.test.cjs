// Node 모의 DOM/네트워크: 실제 브라우저 새 탭·OFF 실측을 대신하지 않는다.
const test = require('node:test');
const assert = require('node:assert/strict');
const { attachClickCapture } = require('../click_beacon.js');
const { searchPage } = require('../catalog_search.js');

function fakeDom(mode, csrfToken = 'c'.repeat(64)) {
  const listeners = {};
  const calls = [];
  const link = {
    dataset: { workId: '7', urlRevision: '3' },
    target: '_blank', href: 'https://example.invalid/page',
  };
  const root = {
    addEventListener(name, callback, options) {
      listeners[name] = { callback, options };
    },
  };
  const navigatorApi = {
    sendBeacon(endpoint, payload) {
      calls.push({ method: 'beacon', endpoint, payload: String(payload) });
      if (mode === 'exception') throw new Error('offline');
      return mode === 'normal';
    },
  };
  const fetchApi = (endpoint, options) => {
    calls.push({ method: 'fetch', endpoint, options });
    if (mode === 'exception') throw new Error('offline');
    if (mode === 'timeout') return new Promise(() => {});
    return Promise.reject(new Error('offline'));
  };
  const stats = attachClickCapture(root, { navigatorApi, fetchApi, csrfToken });
  return { listeners, calls, link, stats };
}

for (const mode of ['normal', 'offline', 'timeout', 'exception']) {
  test(`동기 클릭 이벤트는 ${mode} 후보 30회 모두 새 탭 링크 기본 동작을 방해하지 않음`, () => {
    const { listeners, calls, link, stats } = fakeDom(mode);
    assert.equal(link.target, '_blank');
    assert.equal(link.href, 'https://example.invalid/page');
    assert.equal(listeners.click.options.passive, true);
    for (let i = 0; i < 30; i++) {
      const event = {
        type: 'click', isTrusted: true,
        target: { closest: () => link },
        preventDefault() { throw new Error('link navigation blocked'); },
      };
      listeners.click.callback(event);
    }
    assert.equal(stats.attempted, 30);
    assert.equal(stats.queued, mode === 'normal' ? 30 : 0);
    assert.ok(calls.length >= 30);
    assert.equal(link.target, '_blank');
    for (const entry of calls.filter((call) => call.method === 'beacon')) {
      assert.equal(entry.endpoint, '/events/click/');
      assert.equal(entry.payload,
        'work_id=7&revision=3&intent=activation&csrfmiddlewaretoken=' + 'c'.repeat(64));
      assert.ok(!entry.payload.includes('visitor'));
    }
  });
}

test('키보드 Enter 클릭과 가운데 버튼만 수집, prefetch/비신뢰 이벤트 무시', () => {
  const { listeners, stats, link } = fakeDom('normal');
  const target = { closest: () => link };
  listeners.click.callback({ isTrusted: false, type: 'click', target });
  listeners.auxclick.callback({ isTrusted: true, type: 'auxclick', button: 2, target });
  listeners.click.callback({ isTrusted: true, type: 'click', detail: 0, target });
  listeners.auxclick.callback({ isTrusted: true, type: 'auxclick', button: 1, target });
  assert.equal(stats.attempted, 2);
});

test('CSRF 토큰 없거나 잘못되면 이벤트 중단, 링크 기본 동작 유지', () => {
  for (const invalid of [null, '', 'invalid']) {
    const { listeners, stats, calls, link } = fakeDom('normal', invalid);
    listeners.click.callback({
      type: 'click', isTrusted: true, target: { closest: () => link },
      preventDefault() { throw new Error('link prevented'); },
    });
    assert.equal(stats.attempted, 0);
    assert.equal(calls.length, 0);
    assert.equal(link.target, '_blank');
  }
});

for (const total of [0, 1, 12, 13, 25, 100, 1000]) {
  test(`정적 탐색 ${total}개 12개 단위 페이지 중복/누락 없이 조회`, () => {
    const works = Array.from({ length: total }, (_, i) => ({
      id: i + 1, name: `작품 ${i}`, description: i === 0 ? 'Python 설명' : '',
      url: `https://example.invalid/${i}`, owner: '합성', origin: '수강생',
    }));
    const latest_ids = works.map((w) => w.id).reverse();
    const popular_ids = works.map((w) => w.id);
    const snapshot = { works, latest_ids, popular_ids };
    for (const sort of ['popular', 'latest']) {
      const ids = [];
      let offset = 0;
      while (true) {
        const page = searchPage(snapshot, { sort, offset });
        assert.ok(page.items.length <= 12);
        ids.push(...page.items.map((w) => w.id));
        if (page.nextOffset === null) break;
        offset = page.nextOffset;
      }
      assert.equal(ids.length, total);
      assert.equal(new Set(ids).size, total);
      assert.deepEqual(ids, sort === 'popular' ? popular_ids : latest_ids);
    }
    assert.deepEqual(searchPage(snapshot, { sort: 'popular', query: 'PYTHON' }).items.map((w) => w.id),
      total ? [1] : []);
    assert.deepEqual(searchPage(snapshot, { sort: 'popular', query: '없는검색어' }).items, []);
    assert.deepEqual(searchPage(snapshot, { sort: 'popular', offset: 1001 }).items, []);
    assert.ok(JSON.stringify(snapshot).indexOf('click_count') < 0);
  });
}

test('잘못된 정렬·오프셋은 거부', () => {
  const snapshot = { works: [], latest_ids: [], popular_ids: [] };
  assert.throws(() => searchPage(snapshot, { sort: 'unknown' }));
  assert.throws(() => searchPage(snapshot, { offset: -1 }));
});
