import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import path from "node:path";
import test from "node:test";

import {fetchCatalog, validateCatalog, fetchPrivateCatalog, validatePrivateCatalog} from "../public/catalog.mjs";
import {createApp, startShell} from "../public/app.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../public");
const CARD = {
  id: "synthetic", title: "합성 카드",
  href: "https://example.com/project-1", image: "/api/images/card.svg",
};
const V1 = () => ({version: "v1", items: [{...CARD}]});
const V2 = () => ({version: "v2", items: []});

function responseOf(body, {status = 200, type = "application/json; charset=utf-8", cache = "no-store, max-age=0"} = {}) {
  return new Response(typeof body === "string" ? body : JSON.stringify(body), {
    status, headers: {"Content-Type": type, "Cache-Control": cache},
  });
}

class FakeNode {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.hidden = false;
    this.textContent = "";
  }

  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) {
    this.children = nodes.flatMap(node => node.tagName === "#fragment" ? node.children : [node]);
  }
}

function fakeDocument() {
  return {
    createDocumentFragment: () => new FakeNode("#fragment"),
    createElement: tag => new FakeNode(tag),
  };
}

function appWithFetch(fetchImpl) {
  const root = new FakeNode("ul");
  const status = new FakeNode("p");
  const app = createApp({root, status, doc: fakeDocument(), fetchImpl});
  return {app, root, status};
}

test("HTML/JS/CSS는 정적 데이터·삭제 marker·이미지 바이트 없이 안전 shell만 포함한다", () => {
  const files = ["index.html", "styles.css", "catalog.mjs", "app.mjs"];
  for (const filename of files) {
    const content = readFileSync(path.join(ROOT, filename), "utf8");
    for (const forbidden of [
      "SP04-GATE-SYNTHETIC-DELETE-CANDIDATE", "project-1", "합성 카드",
      "data:image/", "<svg", "<img", "<li class=\"card\"",
    ]) {
      assert.equal(content.includes(forbidden), false, `${filename} contains ${forbidden}`);
    }
  }
  const html = readFileSync(path.join(ROOT, "index.html"), "utf8");
  assert.match(html, /<script type="module" src="\/app\.mjs"><\/script>/);
  assert.match(html, /connect-src 'self'/);
  assert.match(html, /img-src 'self'/);
  assert.doesNotMatch(html, /<script(?:\s[^>]*)?>[^<]+<\/script>/i);
  const appSource = readFileSync(path.join(ROOT, "app.mjs"), "utf8");
  assert.doesNotMatch(appSource, /innerHTML|insertAdjacentHTML|document\.write/);
  assert.match(appSource, /setInterval\(/);
  assert.match(appSource, /visibilitychange/);
  assert.match(appSource, /pageshow/);
  assert.match(appSource, /"focus"/);
});

test("카탈로그는 동일 오리진 절대 경로로 GET, 캐시·리다이렉트 차단", async () => {
  const seen = [];
  const catalog = await fetchCatalog({fetchImpl: (url, options) => {
    seen.push([url, options]);
    return Promise.resolve(responseOf(V1()));
  }});
  assert.deepEqual(catalog, V1());
  assert.equal(seen.length, 1);
  assert.equal(seen[0][0], "/api/catalog");
  assert.equal(seen[0][1].method, "GET");
  assert.equal(seen[0][1].cache, "no-store");
  assert.equal(seen[0][1].redirect, "error");
  assert.equal(seen[0][1].credentials, "same-origin");
  assert.equal(seen[0][1].headers.Accept, "application/json");
  assert.ok(seen[0][1].signal instanceof AbortSignal);
});

test("비공개 매개 카탈로그는 세대와 정확한 이미지 경로를 확인하고 카드에 연결", async () => {
  const item = {id: "synth", title: "비공개 합성 작품", href: "https://example.com/project",
    image: "/api/media/images/synth.webp"};
  const calls = [];
  const data = {generation: 5, items: [item]};
  const root = new FakeNode("ul");
  // 새 로더를 지정해도 기존 DOM 렌더러의 안전한 새 탭/텍스트 정책을 재사용한다.
  const privateApp = createApp({root, status: new FakeNode("p"), doc: fakeDocument(),
    fetchImpl: async (url, options) => {calls.push([url, options]); return responseOf(data);},
    loadCatalog: fetchPrivateCatalog});
  await privateApp.refresh();
  assert.equal(root.children.length, 1);
  assert.equal(root.children[0].children[0].children[0].src, item.image);
  assert.equal(root.children[0].children[0].rel, "noopener noreferrer");
  assert.equal(calls[0][0], "/api/media/catalog");
  assert.equal(calls[0][1].cache, "no-store");
  assert.deepEqual(validatePrivateCatalog(data), data);
  privateApp.stop();
});

test("실험 UI 쿼리에서 비공개 API를 선택하며 503 차단 뒤 기존 카드를 제거", async () => {
  const root = new FakeNode("ul");
  const status = new FakeNode("p");
  const doc = {
    ...fakeDocument(), hidden: false,
    getElementById: id => id === "gallery" ? root : status,
    addEventListener() {}, removeEventListener() {},
  };
  let calls = 0;
  const fetchImpl = async (url) => {
    assert.equal(url, "/api/media/catalog");
    calls++;
    if (calls === 1) return responseOf({generation: 5, items: [{
      id: "synth", title: "합성", href: "https://example.com/x",
      image: "/api/media/images/synth.webp",
    }]});
    return responseOf("maintenance", {status: 503});
  };
  const win = {
    location: {search: "?private-media=1"},
    setInterval: () => 1, clearInterval() {},
    addEventListener() {}, removeEventListener() {},
  };
  const shell = startShell({win, doc, fetchImpl});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(root.children.length, 1);
  assert.equal(root.children[0].children[0].children[0].src, "/api/media/images/synth.webp");
  shell.stop();
  assert.equal(root.children.length, 0);
  assert.match(status.textContent, /안전하게 표시/);
  assert.equal(calls, 1);
  const second = startShell({win, doc, fetchImpl});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(root.children.length, 0);
  assert.match(status.textContent, /안전하게 표시/);
  second.stop();
});

test("비공개 카탈로그 형식/세대/이미지 변경 오류는 노출 없이 거부", async () => {
  const validItem = {id: "synth", title: "합성", href: "https://example.com/x",
    image: "/api/media/images/synth.webp"};
  const bad = [
    {generation: 0, items: []}, {generation: 1.5, items: []},
    {generation: 5, items: [validItem], leaked: true},
    {generation: 5, items: [validItem, validItem]},
    {generation: 5, items: [{...validItem, image: "/api/images/card.svg"}]},
    {generation: 5, items: [{...validItem, image: "/api/media/images/other.webp"}]},
    {generation: 5, items: [{...validItem, href: "https://attacker.invalid/"}]},
  ];
  for (const item of bad) assert.throws(() => validatePrivateCatalog(item));
  await assert.rejects(fetchPrivateCatalog({fetchImpl: async () => responseOf("maintenance", {status: 503})}));
});

test("차단 상태와 비정상 HTTP·응답 형식·본문 초과·JSON 손상은 항상 실패", async () => {
  const responses = [
    responseOf("maintenance", {status: 503, type: "text/plain"}),
    responseOf("not found", {status: 404}),
    responseOf("<html></html>", {type: "text/html"}),
    responseOf(V1(), {cache: "public, max-age=3600"}),
    responseOf("not json"),
    responseOf(" ".repeat(65537)),
    responseOf(V1(), {type: "application/javascript"}),
  ];
  for (const response of responses) {
    await assert.rejects(fetchCatalog({fetchImpl: async () => response}));
  }
});

test("응답 시간 초과는 대기 중이던 요청을 abort하고 실패한다", async () => {
  let signal;
  await assert.rejects(fetchCatalog({timeoutMs: 5, fetchImpl: (_url, options) => {
    signal = options.signal;
    return new Promise(() => {});
  }}), /catalog_timeout/);
  assert.equal(signal.aborted, true);
});

test("카탈로그 버전/키/형식/중복 ID/비어 있지 않은 V2는 전부 거부한다", () => {
  const cases = [
    null, {}, {version: "blocked", items: []},
    {version: "v1", items: null},
    {version: "v1", items: [], unexpected: true},
    {version: "v1", items: "not-an-array"},
    {version: "v2", items: [{...CARD}]},
    {version: "v1", items: Array.from({length: 33}, (_, i) => ({...CARD, id: `card${i}`}))},
    {version: "v1", items: [{...CARD, id: ""}]},
    {version: "v1", items: [{...CARD, id: "../wrong"}]},
    {version: "v1", items: [{...CARD, title: ""}]},
    {version: "v1", items: [{...CARD, title: "bad\nname"}]},
    {version: "v1", items: [{...CARD, title: 1}]},
    {version: "v1", items: [{...CARD, unexpected: true}]},
    {version: "v1", items: [{...CARD}, {...CARD}]},
  ];
  for (const invalid of cases) {
    assert.throws(() => validateCatalog(invalid), undefined, JSON.stringify(invalid)?.slice(0, 120));
  }
  assert.deepEqual(validateCatalog(V2()), V2());
});

test("링크 origin allowlist·HTTPS·자격정보·제어 문자 검증", () => {
  const badLinks = [
    "javascript:alert(1)", "data:text/html,hi", "http://example.com/project",
    "https://example.com.evil.test/path", "https://sub.example.com/path",
    "https://evil.example.com@attacker.test/", "https://user:pw@example.com/project",
    "//example.com/project", "https://example.com:444/project",
    "https://example.com\n.evil.test", "https://example.com\\@attacker.test/path",
  ];
  for (const href of badLinks) {
    assert.throws(() => validateCatalog({version: "v1", items: [{...CARD, href}]}), /catalog_href_invalid/);
  }
  assert.equal(validateCatalog(V1()).items[0].href, CARD.href);
});

test("이미지는 정해진 동일 오리진 API 프록시 경로만 허용", () => {
  const badImages = [
    "https://example.com/image.svg", "https://evil.test/image.png",
    "//example.com/image.svg", "data:image/svg+xml;base64,AA==",
    "/images/card.svg", "/api/images/../secret.svg",
    "/api/images/card.svg?cache=1", "/api/images/card.svg#old",
    "/api/images/%63ard.svg", "/api/images/a/b.png",
    "/api/images/back\\slash.png", "/api/images/image.html",
  ];
  for (const image of badImages) {
    assert.throws(() => validateCatalog({version: "v1", items: [{...CARD, image}]}), /catalog_image_invalid/);
  }
});

test("XSS 형태의 제목은 텍스트로만 표시하고 안전한 새 탭 속성 유지", async () => {
  const title = `<img src=x onerror=alert(1)>`;
  const fixture = {version: "v1", items: [{...CARD, title}]};
  const {app, root, status} = appWithFetch(async () => responseOf(fixture));
  await app.refresh();
  assert.equal(status.hidden, true);
  assert.equal(root.hidden, false);
  assert.equal(root.children.length, 1);
  const card = root.children[0];
  const link = card.children[0];
  assert.equal(link.tagName, "a");
  assert.equal(link.target, "_blank");
  assert.equal(link.rel, "noopener noreferrer");
  assert.equal(link.href, CARD.href);
  assert.equal(link.children[0].src, "/api/images/card.svg");
  assert.equal(link.children[0].referrerPolicy, "no-referrer");
  assert.equal(link.children[1].textContent, title);
  assert.equal(link.children[1].children.length, 0);
});

test("이전 정상 목록도 차단 503·손상·안전 V2에서 잔존하지 않는다", async () => {
  const responses = [responseOf(V1()), responseOf("maintenance", {status: 503}),
    responseOf(V1()), responseOf("{malformed"), responseOf(V1()), responseOf(V2())];
  const {app, root, status} = appWithFetch(async () => responses.shift());
  await app.refresh();
  assert.equal(root.children.length, 1);
  await app.refresh();
  assert.equal(root.children.length, 0);
  assert.equal(root.hidden, true);
  assert.match(status.textContent, /안전하게 표시/);
  await app.refresh();
  assert.equal(root.children.length, 1);
  await app.refresh();
  assert.equal(root.children.length, 0);
  await app.refresh();
  assert.equal(root.children.length, 1);
  await app.refresh();
  assert.equal(root.children.length, 0);
  assert.equal(root.hidden, true);
  assert.equal(status.textContent, "현재 공개된 작품이 없습니다.");
});

test("느린 이전 응답이 뒤늦게 오더라도 최신 차단 결과를 덮어쓰지 않는다", async () => {
  let resolveOld;
  let fetchCount = 0;
  const {app, root, status} = appWithFetch(() => {
    fetchCount++;
    if (fetchCount === 1) return new Promise(resolve => { resolveOld = resolve; });
    return Promise.resolve(responseOf("maintenance", {status: 503}));
  });
  const oldLoad = app.refresh();
  await app.refresh();
  resolveOld(responseOf(V1()));
  await oldLoad;
  assert.equal(root.children.length, 0);
  assert.equal(root.hidden, true);
  assert.match(status.textContent, /안전하게 표시/);
});

test("열린 탭의 주기·focus/pageshow/visibility 복귀 재검증, 타이머와 리스너 정리", async () => {
  const timers = new Map();
  let nextTimer = 0;
  const winHandlers = new Map();
  const docHandlers = new Map();
  let calls = 0;
  const root = new FakeNode("ul");
  const status = new FakeNode("p");
  const doc = {
    ...fakeDocument(),
    hidden: false,
    getElementById: id => id === "gallery" ? root : status,
    addEventListener: (type, handler) => docHandlers.set(type, handler),
    removeEventListener: (type, handler) => {
      if (docHandlers.get(type) === handler) docHandlers.delete(type);
    },
  };
  const win = {
    setInterval(handler, ms) { assert.equal(ms, 15_000); timers.set(++nextTimer, handler); return nextTimer; },
    clearInterval(id) { timers.delete(id); },
    addEventListener: (type, handler) => winHandlers.set(type, handler),
    removeEventListener: (type, handler) => {
      if (winHandlers.get(type) === handler) winHandlers.delete(type);
    },
  };
  const fetchImpl = async () => {
    calls++;
    return responseOf(calls === 1 ? V1() : "maintenance", calls === 1 ? {} : {status: 503});
  };
  const tick = () => new Promise(resolve => setImmediate(resolve));

  const shell = startShell({win, doc, fetchImpl});
  assert.equal(startShell({win, doc, fetchImpl}), shell);
  assert.equal(timers.size, 1);
  await tick();
  assert.equal(root.children.length, 1);

  timers.values().next().value();
  await tick();
  assert.equal(root.children.length, 0);
  assert.match(status.textContent, /안전하게 표시/);
  doc.hidden = true;
  timers.values().next().value();
  docHandlers.get("visibilitychange")();
  await tick();
  assert.equal(calls, 2, "숨김 탭은 백그라운드 GET을 생략");
  doc.hidden = false;
  docHandlers.get("visibilitychange")();
  winHandlers.get("focus")();
  winHandlers.get("pageshow")();
  await tick();
  assert.equal(calls, 5);

  shell.stop();
  shell.stop();
  assert.equal(timers.size, 0);
  assert.equal(winHandlers.size, 0);
  assert.equal(docHandlers.size, 0);
  assert.equal(root.children.length, 0);
  const another = startShell({win, doc, fetchImpl});
  assert.notEqual(shell, another, "정리 후에만 다시 연결");
  another.stop();
});
