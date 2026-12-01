import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import test from "node:test";
import {handlePublicFetch} from "../src/public-gate.mjs";
import {isPrivateMediaPath} from "../src/private-media.mjs";

const BASE = "https://synthetic.invalid";
const SAFE = {generation: 5, barrier: 4, mode: "v2"};
const BLOCKED = {generation: 6, barrier: 6, mode: "blocked"};
const RECOVERED = {generation: 7, barrier: 6, mode: "v2"};
const IMAGE = Uint8Array.from([82, 73, 70, 70, 4, 0, 0, 0, 87, 69, 66, 80, 0, 1, 2, 3]);
const SHA = createHash("sha256").update(IMAGE).digest("hex");
const ITEM = {
  id: "safe_card", title: "안전한 합성 작품",
  href: "https://example.com/project-2", image: "/api/media/images/safe_card.webp",
  sha256: SHA, published_generation: 5,
};

function catalogObject(value) {
  const raw = typeof value === "string" ? value : JSON.stringify(value);
  return {size: Buffer.byteLength(raw), text: async () => raw};
}

function imageObject(bytes = IMAGE, contentType = "image/webp") {
  return {size: bytes.byteLength, httpMetadata: {contentType},
    arrayBuffer: async () => Uint8Array.from(bytes).buffer};
}

function envWith({state = SAFE, catalog = {generation: 5, items: [ITEM]},
  image = imageObject(), onRead = () => {}} = {}) {
  let current = state;
  const reads = [];
  const objects = new Map([
    ["catalog/latest.json", catalog === null ? null : catalogObject(catalog)],
    ["images/safe_card.webp", image],
  ]);
  return {
    reads,
    updateState: next => { current = next; },
    SAFETY: {getByName: () => ({fetch: async () => new Response(JSON.stringify(current))})},
    PRIVATE_MEDIA: {get: async key => {
      reads.push(key);
      onRead(key);
      return objects.has(key) ? objects.get(key) : null;
    }},
    objects,
  };
}

async function fetch(path, env, method = "GET") {
  const response = await handlePublicFetch(new Request(BASE + path, {method}), env);
  const body = new Uint8Array(await response.arrayBuffer());
  return {status: response.status, body, text: new TextDecoder().decode(body),
    type: response.headers.get("Content-Type"),
    cache: response.headers.get("Cache-Control"),
    generation: response.headers.get("X-Synthetic-Safety-Generation")};
}

test("합성 안전 V2의 비공개 카탈로그와 WebP 이미지만 Worker 매개 응답으로 공개", async () => {
  const env = envWith();
  const catalog = await fetch("/api/media/catalog", env);
  assert.equal(catalog.status, 200);
  assert.match(catalog.cache, /^no-store/);
  assert.equal(catalog.generation, "5");
  assert.deepEqual(JSON.parse(catalog.text), {
    generation: 5, items: [{
      id: ITEM.id, title: ITEM.title, href: ITEM.href, image: ITEM.image,
    }],
  });
  assert.equal(catalog.text.includes(SHA), false, "내부 SHA를 공개 API에 넣지 않는다");
  const image = await fetch(ITEM.image, env);
  assert.equal(image.status, 200);
  assert.equal(image.type, "image/webp");
  assert.equal(image.generation, "5");
  assert.deepEqual(image.body, IMAGE);
  assert.deepEqual(env.reads, ["catalog/latest.json", "catalog/latest.json", "images/safe_card.webp"]);
});

test("차단 상태 또는 비공개 R2 미설정은 503: 저장소 접근도 막는다", async () => {
  const blocked = envWith({state: BLOCKED});
  for (const path of ["/api/media/catalog", ITEM.image]) {
    const response = await fetch(path, blocked);
    assert.equal(response.status, 503);
    assert.match(response.cache, /^no-store/);
    assert.equal(response.generation, null);
  }
  assert.deepEqual(blocked.reads, []);

  const noBinding = envWith();
  delete noBinding.PRIVATE_MEDIA;
  assert.equal((await fetch("/api/media/catalog", noBinding)).status, 503);
  assert.equal((await fetch(ITEM.image, noBinding)).status, 503);
});

test("이전 세대 카탈로그·이미지의 데이터 잔존은 차단되고 삭제된 이미지는 404", async () => {
  const stale = envWith({catalog: {generation: 3, items: [{...ITEM, published_generation: 3}]}});
  assert.equal((await fetch("/api/media/catalog", stale)).status, 503);
  assert.equal((await fetch(ITEM.image, stale)).status, 503);
  assert.equal(stale.reads.includes("images/safe_card.webp"), false);

  const deleted = envWith({catalog: {generation: 5, items: []}});
  const oldImage = await fetch(ITEM.image, deleted);
  assert.equal(oldImage.status, 404);
  assert.match(oldImage.cache, /^no-store/);
  assert.deepEqual(deleted.reads, ["catalog/latest.json"]);
  assert.equal(JSON.parse((await fetch("/api/media/catalog", deleted)).text).items.length, 0);
});

test("6세대 차단·7세대 복구에서는 5세대 백업 카탈로그와 예전 이미지가 다시 노출되지 않는다", async () => {
  const oldBackup = envWith({state: RECOVERED});
  assert.equal((await fetch("/api/media/catalog", oldBackup)).status, 503);
  assert.equal((await fetch(ITEM.image, oldBackup)).status, 503);
  assert.equal(oldBackup.reads.includes("images/safe_card.webp"), false);

  const fresh = envWith({state: RECOVERED, catalog: {generation: 7, items: []}});
  const catalog = await fetch("/api/media/catalog", fresh);
  assert.equal(catalog.status, 200);
  assert.deepEqual(JSON.parse(catalog.text), {generation: 7, items: []});
  const image = await fetch(ITEM.image, fresh);
  assert.equal(image.status, 404);
  assert.equal(image.generation, "7");
});

test("원본 이미지 변조·오류 콘텐츠 유형·크기 제한은 503으로 거부", async () => {
  for (const variant of [
    {image: imageObject(Uint8Array.from([1, 2, 3]))},
    {image: imageObject(IMAGE, "text/html")},
    {image: {...imageObject(), size: 1024 * 1024 + 1}},
    {image: {...imageObject(), size: IMAGE.length + 1}},
    {image: null},
  ]) {
    const result = await fetch(ITEM.image, envWith(variant));
    assert.equal(result.status, 503);
    assert.match(result.cache, /^no-store/);
  }
});

test("카탈로그의 잘못된 URL·경로·키·중복·크기·매개세대는 503", async () => {
  const invalid = [
    {generation: 5, items: [{...ITEM, href: "https://evil.example/project"}]},
    {generation: 5, items: [{...ITEM, href: "javascript:alert(1)"}]},
    {generation: 5, items: [{...ITEM, image: "https://example.com/p.webp"}]},
    {generation: 5, items: [{...ITEM, image: "/images/safe_card.webp"}]},
    {generation: 5, items: [{...ITEM, published_generation: 4}]},
    {generation: 5, items: [{...ITEM, unexpected: true}]},
    {generation: 5, items: [ITEM, ITEM]},
    {generation: "5", items: []},
    {generation: 5, items: Array.from({length: 33}, (_, i) => ({...ITEM, id: `c${i}`,
      image: `/api/media/images/c${i}.webp`}))},
    "not-json",
    null,
    {generation: 5, items: [], unexpected: true},
  ];
  for (const data of invalid) {
    const response = await fetch("/api/media/catalog", envWith({catalog: data}));
    assert.equal(response.status, 503);
  }
  const oversized = envWith({catalog: {generation: 5, items: []}});
  oversized.objects.set("catalog/latest.json", {...catalogObject("{}"), size: 32769});
  assert.equal((await fetch("/api/media/catalog", oversized)).status, 503);
});

test("원장 상태가 비공개 스토리지 조회 중 바뀌면 신규 응답을 모두 차단", async () => {
  const env = envWith({onRead: key => {
    if (key === "catalog/latest.json") env.updateState(BLOCKED);
  }});
  for (const path of ["/api/media/catalog", ITEM.image]) {
    env.updateState(SAFE);
    assert.equal((await fetch(path, env)).status, 503);
  }
});

test("비정상 이미지 경로·POST·원본 비공개 객체 경로는 접근할 수 없음", async () => {
  for (const path of [
    "/api/media/images/../safe_card.webp",
    "/api/media/images/%73afe_card.webp",
    "/api/media/images/safe_card.svg",
    "/api/media/images/safe_card.webp/extra",
    "/images/safe_card.webp",
    "/catalog/latest.json",
  ]) {
    assert.equal(isPrivateMediaPath(path), false);
    assert.equal((await fetch(path, envWith())).status, 404);
  }
  assert.equal((await fetch("/api/media/catalog", envWith(), "POST")).status, 404);
});
