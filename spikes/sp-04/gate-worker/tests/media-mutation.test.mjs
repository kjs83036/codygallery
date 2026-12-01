import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import test from "node:test";
import {applyKvMediaMutation, applySafetyChange, readPublicSafetyState} from "../src/media-mutation.mjs";
import {handlePublicFetch} from "../src/public-gate.mjs";

const SAFE = {generation: 5, barrier: 4, mode: "v2"};
const ORIGINAL = Uint8Array.from([82, 73, 70, 70, 4, 0, 0, 0, 87, 69, 66, 80, 1, 2, 3, 4]);
const REPLACEMENT = Uint8Array.from([82, 73, 70, 70, 4, 0, 0, 0, 87, 69, 66, 80, 5, 6, 7, 8]);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const ITEM = {id: "card", title: "합성 작품", href: "https://example.com/old",
  image: "/api/media/images/card.webp", sha256: sha(ORIGINAL), published_generation: 5};
const TOKEN = "synthetic-".repeat(6);
const encoder = new TextEncoder();

function blob(bytes, contentType) {
  return {value: Uint8Array.from(bytes).buffer, metadata: {contentType}};
}

function deferred() {
  let release;
  const promise = new Promise(resolve => { release = resolve; });
  return {promise, release};
}

class MemoryStorage {
  constructor(events) {
    this.events = events;
    const initialCatalog = {generation: 5, items: [structuredClone(ITEM)]};
    this.data = new Map([
      ["state", structuredClone(SAFE)],
      ["media_catalog", initialCatalog],
      ["media_catalog_sha256", sha(encoder.encode(JSON.stringify(initialCatalog)))],
    ]);
    this.queue = Promise.resolve();
    this.transactions = 0;
    this.failTransaction = 0;
  }
  get(key) { return this.data.get(key); }
  async transaction(callback) {
    const previous = this.queue;
    const next = deferred();
    this.queue = next.promise;
    await previous;
    const txNumber = ++this.transactions;
    const draft = new Map([...this.data].map(([key, value]) => [key, structuredClone(value)]));
    const tx = {
      get: async key => draft.get(key),
      put: async (key, value) => {
        draft.set(key, structuredClone(value));
        this.events.push(`do:put:${key}:${value?.mode ?? value?.generation ?? ""}`);
      },
      delete: async key => { draft.delete(key); this.events.push(`do:delete:${key}`); },
    };
    try {
      const result = await callback(tx);
      if (txNumber === this.failTransaction) throw new Error("DO transaction failed");
      this.data = draft;
      this.events.push(`do:commit:${txNumber}`);
      return result;
    } finally {
      next.release();
    }
  }
}

class MemoryKV {
  constructor(events, storage) {
    this.events = events;
    this.storage = storage;
    this.data = new Map([
      ["catalog/g-5.json", blob(encoder.encode(JSON.stringify({generation: 5, items: [ITEM]})),
        "application/json")],
      [`images/${ITEM.sha256}.webp`, blob(ORIGINAL, "image/webp")],
    ]);
    this.failPutKey = null;
    this.failDelete = false;
    this.pauseOnKey = null;
    this.started = null;
    this.resume = null;
    this.stale = new Map();
    this.rejectRapidSameKey = false;
    this.writtenKeys = new Set();
  }
  async get() { throw new Error("KV get 대신 getWithMetadata 사용"); }
  async getWithMetadata(key) {
    this.events.push(`kv:get:${key}`);
    return this.stale.get(key) ?? this.data.get(key) ?? {value: null, metadata: null};
  }
  async put(key, value, options) {
    const state = this.storage.get("state");
    assert.equal(state.mode, "blocked", "DO가 안전 차단을 먼저 확정해야 KV 쓰기가 가능하다");
    assert.ok(this.storage.get("media_pending"), "쓰기 중 예약 기록 보존");
    this.events.push(`kv:put:${key}`);
    if (key === this.pauseOnKey) {
      this.started?.release();
      await this.resume.promise;
    }
    if (key === this.failPutKey) throw new Error("KV write failed");
    if (this.rejectRapidSameKey && this.writtenKeys.has(key)) throw new Error("KV 429 same-key write");
    this.data.set(key, blob(value, options.metadata.contentType));
    this.writtenKeys.add(key);
  }
  async delete(key) {
    assert.equal(this.storage.get("state").mode, "blocked");
    this.events.push(`kv:delete:${key}`);
    if (this.failDelete) throw new Error("KV delete failed");
    if (this.rejectRapidSameKey && this.writtenKeys.has(key)) {
      throw new Error("KV 429 same-key delete");
    }
    this.data.delete(key);
    this.writtenKeys.add(key);
  }
}

function harness() {
  const events = [];
  const storage = new MemoryStorage(events);
  const kv = new MemoryKV(events, storage);
  const stub = {
    async fetch(request) {
      const incoming = request instanceof Request ? request : new Request(request);
      const url = new URL(incoming.url);
      if (incoming.method === "GET") {
        const state = await readPublicSafetyState(storage, env.PRIVATE_MEDIA);
        return state ? new Response(JSON.stringify(state)) :
          new Response("maintenance", {status: 503});
      }
      const change = await incoming.json();
      const result = url.pathname === "/media"
        ? await applyKvMediaMutation(storage, env.PRIVATE_MEDIA, change)
        : await applySafetyChange(storage, change);
      const {status, ...body} = result;
      return new Response(JSON.stringify(body), {status});
    },
  };
  const env = {CONTROL_TOKEN: TOKEN, PRIVATE_MEDIA: kv,
    SAFETY: {getByName(name) {
      assert.equal(name, "sp04-gate-only");
      return stub;
    }}};
  async function api(path, method = "GET", body, token = TOKEN) {
    const request = new Request(`https://synthetic.invalid${path}`, {
      method, headers: {Authorization: `Bearer ${token}`},
      ...(body ? {body: JSON.stringify(body)} : {}),
    });
    return handlePublicFetch(request, env);
  }
  return {events, storage, kv, env, api};
}

function setManifest(h, items) {
  const manifest = {generation: 5, items};
  const raw = JSON.stringify(manifest);
  h.storage.data.set("media_catalog", manifest);
  h.storage.data.set("media_catalog_sha256", sha(encoder.encode(raw)));
  h.kv.data.set("catalog/g-5.json", blob(encoder.encode(raw), "application/json"));
}

const upsert = () => ({
  expected_generation: 5, action: "upsert",
  item: {id: "card", title: "수정한 합성", href: "https://example.com/new"},
  image_base64: Buffer.from(REPLACEMENT).toString("base64"),
});
const remove = () => ({expected_generation: 5, action: "delete", id: "card"});
const collect = (generation = 6) => ({expected_generation: generation, action: "collect_pending"});

test("인증된 KV 이미지 교체는 DO 선행 차단 → SHA 불변 키·세대별 카탈로그 → DO 재개 순서를 지킨다", async () => {
  const h = harness();
  let response = await h.api("/__media", "POST", upsert());
  assert.equal(response.status, 200);
  assert.equal((await response.json()).generation, 7);
  assert.deepEqual(h.storage.get("state"), {generation: 7, barrier: 6, mode: "v2"});
  assert.equal(h.storage.get("media_pending"), undefined);
  assert.equal(h.kv.data.has(`images/${ITEM.sha256}.webp`), false);
  assert.equal(h.kv.data.has("catalog/g-5.json"), true, "기존 카탈로그는 덮어쓰지 않는다");
  assert.equal(h.kv.data.has("catalog/latest.json"), false);
  const block = h.events.indexOf("do:commit:1");
  const putImage = h.events.indexOf(`kv:put:images/g-7/${sha(REPLACEMENT)}.webp`);
  const putCatalog = h.events.indexOf("kv:put:catalog/g-7.json");
  const release = h.events.indexOf("do:commit:2");
  assert.ok(block >= 0 && block < putImage && putImage < putCatalog && putCatalog < release);

  response = await h.api("/api/media/catalog");
  assert.equal(response.status, 200, JSON.stringify(h.events));
  assert.match(response.headers.get("cache-control"), /^no-store/);
  const catalog = await response.json();
  assert.equal(catalog.generation, 7);
  assert.equal(catalog.items[0].title, "수정한 합성");
  response = await h.api("/api/media/images/card.webp");
  assert.equal(response.status, 200);
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), REPLACEMENT);
});

test("긴급 삭제는 DO 선행 차단 후 새 카탈로그에서 삭제하고 남은 오래된 KV 이미지가 있어도 404", async () => {
  const h = harness();
  h.kv.stale.set(`images/${ITEM.sha256}.webp`, blob(ORIGINAL, "image/webp"));
  let response = await h.api("/__media", "POST", remove());
  assert.equal(response.status, 200);
  assert.equal(h.storage.get("state").generation, 7);
  assert.ok(h.events.indexOf("do:commit:1") < h.events.indexOf(`kv:delete:images/${ITEM.sha256}.webp`));
  response = await h.api("/api/media/images/card.webp");
  assert.equal(response.status, 404, JSON.stringify(h.events));
  assert.match(response.headers.get("cache-control"), /^no-store/);
  response = await h.api("/api/media/catalog");
  assert.equal(response.status, 200);
  assert.deepEqual((await response.json()).items, []);
  assert.equal(h.events.includes(`kv:get:images/${ITEM.sha256}.webp`), false);
});

test("오래된 목록을 새 세대 키에서 KV가 잘못 돌려줘도 과거 카드/이미지를 공개하지 않는다", async () => {
  const h = harness();
  assert.equal((await h.api("/__media", "POST", remove())).status, 200);
  h.kv.stale.set("catalog/g-7.json", h.kv.data.get("catalog/g-5.json"));
  for (const path of ["/api/media/catalog", "/api/media/images/card.webp"]) {
    const response = await h.api(path);
    assert.equal(response.status, 503);
    assert.equal(await response.text(), "maintenance");
  }
});

test("KV 이미지·카탈로그·삭제·DO 게시 실패는 blocked 고정, 기존 제어 복귀·재요청을 거부", async () => {
  for (const failure of ["image", "catalog", "delete", "publish"]) {
    const h = harness();
    const payload = failure === "image" || failure === "catalog" ? upsert() : remove();
    if (failure === "image") h.kv.failPutKey = `images/g-7/${sha(REPLACEMENT)}.webp`;
    if (failure === "catalog") h.kv.failPutKey = "catalog/g-7.json";
    if (failure === "delete") h.kv.failDelete = true;
    if (failure === "publish") h.storage.failTransaction = 2;
    const response = await h.api("/__media", "POST", payload);
    assert.equal(response.status, 503, failure);
    assert.deepEqual(h.storage.get("state"), {generation: 6, barrier: 6, mode: "blocked"}, failure);
    assert.deepEqual(h.storage.get("media_pending"),
      {blocked_generation: 6, publish_generation: 7}, failure);
    assert.equal((await h.api("/api/media/catalog")).status, 503);
    assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
    assert.equal((await h.api("/__media", "POST", upsert())).status, 409);
    const control = await h.api("/__control", "POST",
      {expected_generation: 6, next_generation: 7, mode: "v2"});
    assert.equal(control.status, 409, failure);
    assert.equal(h.storage.get("state").mode, "blocked");
  }
  const blocked = harness();
  blocked.storage.failTransaction = 1;
  assert.equal((await blocked.api("/__media", "POST", upsert())).status, 503);
  assert.equal(blocked.kv.data.has("catalog/g-7.json"), false);
});

test("DO 원자 선점을 두 writer가 경합하면 하나만 게시하고 나머지는 KV에 쓰지 않는다", async () => {
  const h = harness();
  h.kv.pauseOnKey = `images/g-7/${sha(REPLACEMENT)}.webp`;
  h.kv.started = deferred();
  h.kv.resume = deferred();
  const first = h.api("/__media", "POST", upsert());
  await h.kv.started.promise;
  const second = await h.api("/__media", "POST", upsert());
  assert.equal(second.status, 409);
  assert.equal(h.storage.get("state").mode, "blocked");
  h.kv.resume.release();
  assert.equal((await first).status, 200);
  assert.equal(h.kv.data.has("catalog/g-7.json"), true);
  assert.equal(h.events.filter(event => event.startsWith("kv:put:images/")).length, 1);
});

test("같은 SHA를 쓰는 다른 카드가 남으면 이미지 객체를 삭제하지 않는다", async () => {
  const h = harness();
  const other = {...ITEM, id: "other", image: "/api/media/images/other.webp"};
  setManifest(h, [ITEM, other]);
  assert.equal((await h.api("/__media", "POST", remove())).status, 200);
  assert.equal(h.kv.data.has(`images/${ITEM.sha256}.webp`), true);
  assert.equal(h.events.some(entry => entry.startsWith("kv:delete:")), false);
  const response = await h.api("/api/media/images/other.webp");
  assert.equal(response.status, 200);
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), ORIGINAL);
});

test("KV 쓰기 중 안전 세대가 별도로 바뀌면 게시가 충돌해 이전 자료를 재개하지 않는다", async () => {
  const h = harness();
  h.kv.pauseOnKey = "catalog/g-7.json";
  h.kv.started = deferred();
  h.kv.resume = deferred();
  const writing = h.api("/__media", "POST", upsert());
  await h.kv.started.promise;
  h.storage.data.set("state", {generation: 8, barrier: 8, mode: "blocked"});
  h.kv.resume.release();
  assert.equal((await writing).status, 409);
  assert.equal(h.storage.get("state").mode, "blocked");
  assert.equal(h.storage.get("media_pending").blocked_generation, 6);
  assert.equal((await h.api("/api/media/catalog")).status, 503);
});

test("빈 신규 카탈로그에서 최초 이미지 등록도 세대별 신규 키로 공개한다", async () => {
  const h = harness();
  setManifest(h, []);
  const result = await h.api("/__media", "POST", upsert());
  assert.equal(result.status, 200);
  assert.equal(h.kv.data.has(`images/g-7/${sha(REPLACEMENT)}.webp`), true);
  const response = await h.api("/api/media/catalog");
  assert.equal(response.status, 200);
  assert.deepEqual((await response.json()).items.map(item => item.id), ["card"]);
});

test("DO media_catalog 부재를 빈 목록으로 간주하지 않고 이전 KV 카탈로그를 보호한다", async () => {
  for (const input of [upsert(), remove()]) {
    const h = harness();
    h.storage.data.delete("media_catalog");
    assert.equal(h.kv.data.has("catalog/g-5.json"), true);
    const response = await h.api("/__media", "POST", input);
    assert.equal(response.status, 503);
    assert.equal((await response.json()).error, "missing_media_catalog");
    assert.deepEqual(h.storage.get("state"), SAFE);
    assert.equal((await h.api("/api/media/images/card.webp")).status, 503,
      "KV에는 이전 카드가 있어도 DO 목록이 빠졌으면 공개하지 않는다");
    assert.equal(h.events.some(event => event.startsWith("kv:put:") || event.startsWith("kv:delete:")), false);
  }
});

test("DO 공개 상태 GET은 pending·목록 SHA 누락·변조 시 503으로 닫는다", async () => {
  for (const mutate of [
    h => h.storage.data.set("media_pending", {blocked_generation: 6, publish_generation: 7}),
    h => h.storage.data.delete("media_catalog_sha256"),
    h => h.storage.data.set("media_catalog_sha256", "0".repeat(64)),
    h => h.storage.data.set("media_catalog", {generation: 5, items: []}),
  ]) {
    const h = harness();
    mutate(h);
    assert.equal(await readPublicSafetyState(h.storage, h.env.PRIVATE_MEDIA), null);
    assert.equal((await h.api("/api/media/catalog")).status, 503);
    assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
  }
});

test("같은 g-7 카탈로그에 삭제 카드를 다시 끼워 넣고 옛 SHA를 캐시해도 재노출은 503", async () => {
  const h = harness();
  assert.equal((await h.api("/__media", "POST", remove())).status, 200);
  const forged = JSON.stringify({generation: 7,
    items: [{...ITEM, published_generation: 7}]});
  h.kv.data.set("catalog/g-7.json", blob(encoder.encode(forged), "application/json"));
  h.kv.stale.set(`images/${ITEM.sha256}.webp`, blob(ORIGINAL, "image/webp"));
  assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
  assert.equal((await h.api("/api/media/catalog")).status, 503);
  assert.equal(h.storage.get("state").mode, "v2", "KV 변조 탐지 자체는 DO 세대를 변경하지 않는다");
});

test("같은 SHA 신속 교체는 다른 이미지 키를 쓰고, 구 키 삭제 429이면 차단한다", async () => {
  const h = harness();
  h.kv.rejectRapidSameKey = true;
  assert.equal((await h.api("/__media", "POST", upsert())).status, 200);
  const sameBytes = {...upsert(), expected_generation: 7};
  assert.equal((await h.api("/__media", "POST", sameBytes)).status, 503);
  assert.deepEqual(h.storage.get("state"), {generation: 8, barrier: 8, mode: "blocked"});
  assert.equal(h.storage.get("media_pending").publish_generation, 9);
  const writes = h.events.filter(event => event.startsWith("kv:put:images/"));
  assert.deepEqual(writes, [
    `kv:put:images/g-7/${sha(REPLACEMENT)}.webp`,
    `kv:put:images/g-9/${sha(REPLACEMENT)}.webp`,
  ]);
  assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
});

test("진행 중인 KV 변경은 인증된 /__control 긴급 차단도 선점하되 v2 재개는 거부한다", async () => {
  const h = harness();
  h.kv.pauseOnKey = "catalog/g-7.json";
  h.kv.started = deferred();
  h.kv.resume = deferred();
  const ongoing = h.api("/__media", "POST", upsert());
  await h.kv.started.promise;
  const safety = await h.api("/__control", "POST",
    {expected_generation: 6, next_generation: 7, mode: "blocked"});
  assert.equal(safety.status, 200);
  assert.deepEqual(h.storage.get("state"), {generation: 7, barrier: 7, mode: "blocked"});
  h.kv.resume.release();
  assert.equal((await ongoing).status, 409);
  assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
});

test("긴급 삭제가 진행 중인 교체를 선점하면 202 차단, 기존 writer의 후속 공개는 거부한다", async () => {
  const h = harness();
  h.kv.pauseOnKey = "catalog/g-7.json";
  h.kv.started = deferred();
  h.kv.resume = deferred();
  const writer = h.api("/__media", "POST", upsert());
  await h.kv.started.promise;
  const emergency = await h.api("/__media", "POST", remove());
  assert.equal(emergency.status, 202);
  assert.deepEqual(await emergency.json(), {
    action: "emergency_blocked", id: "card", generation: 7,
  });
  assert.deepEqual(h.storage.get("state"), {generation: 7, barrier: 7, mode: "blocked"});
  assert.equal(h.storage.get("media_emergency").id, "card");
  h.kv.resume.release();
  assert.equal((await writer).status, 409);
  assert.equal(h.storage.get("media_pending").blocked_generation, 6);
  assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
  assert.equal((await h.api("/api/media/catalog")).status, 503);
  assert.equal((await h.api("/__control", "POST",
    {expected_generation: 7, next_generation: 8, mode: "v2"})).status, 409);
});

test("무권한·잘못된 입력·삭제 대상 없음은 저장·차단하지 않는다", async () => {
  const h = harness();
  assert.equal((await h.api("/__media", "POST", upsert(), "wrong-token")).status, 403);
  assert.equal((await h.api("/__media", "GET")).status, 405);
  assert.equal((await h.api("/__media", "POST", {...upsert(), expected_generation: 4})).status, 409);
  assert.equal((await h.api("/__media", "POST", {...upsert(), image_base64: "%%%"})).status, 400);
  assert.equal((await h.api("/__media", "POST", {...upsert(), item: {...upsert().item, href: "https://bad.invalid"}})).status, 400);
  assert.equal((await h.api("/__media", "POST",
    {expected_generation: 5, action: "delete", id: "absent"})).status, 404);
  assert.equal(h.storage.get("state").generation, 5);
  assert.equal(h.kv.data.has("catalog/g-7.json"), false);
});

test("무료 저장 한계를 넘는 이미지·33번째 카드·누락된 KV 바인딩은 게시 전 차단한다", async () => {
  const large = harness();
  const tooLarge = Uint8Array.from({length: 1024 * 1024 + 1}, (_, index) =>
    index < 4 ? "RIFF".charCodeAt(index) : index >= 8 && index < 12
      ? "WEBP".charCodeAt(index - 8) : 0);
  const invalidSize = {...upsert(), image_base64: Buffer.from(tooLarge).toString("base64")};
  assert.equal((await large.api("/__media", "POST", invalidSize)).status, 400);
  assert.deepEqual(large.storage.get("state"), SAFE);
  assert.equal(large.events.some(event => event.startsWith("kv:put:")), false);

  const full = harness();
  setManifest(full, Array.from({length: 32}, (_, index) => {
      const id = `card_${index}`;
      return {...ITEM, id, image: `/api/media/images/${id}.webp`};
    }));
  const overflow = {...upsert(), item: {...upsert().item, id: "extra"}};
  assert.equal((await full.api("/__media", "POST", overflow)).status, 400);
  assert.equal(full.storage.get("state").generation, 5);

  const missing = harness();
  missing.env.PRIVATE_MEDIA = undefined;
  assert.equal((await missing.api("/__media", "POST", upsert())).status, 503);
  assert.equal(missing.storage.get("state").generation, 5);
});

test("실패한 게시의 신규 고아 KV 객체만 수거하고 이전 참조 및 공개 차단은 유지한다", async () => {
  const h = harness();
  const other = {...ITEM, id: "other", image: "/api/media/images/other.webp"};
  setManifest(h, [ITEM, other]);
  h.storage.failTransaction = 2;
  assert.equal((await h.api("/__media", "POST", upsert())).status, 503);
  const orphan = `images/g-7/${sha(REPLACEMENT)}.webp`;
  assert.ok(h.kv.data.has(orphan));
  assert.ok(h.kv.data.has("catalog/g-7.json"));
  h.kv.stale.set(orphan, h.kv.data.get(orphan));

  const result = await h.api("/__media", "POST", collect());
  assert.equal(result.status, 202);
  assert.equal((await result.json()).action, "pending_gc_delete_accepted");
  assert.equal(h.kv.data.has(orphan), false);
  assert.equal(h.kv.data.has("catalog/g-7.json"), false);
  assert.ok(h.kv.data.has(`images/${ITEM.sha256}.webp`));
  assert.ok(h.kv.data.has("catalog/g-5.json"));
  assert.ok(h.storage.get("media_pending"));
  assert.equal(h.storage.get("state").mode, "blocked");
  assert.equal((await h.api("/api/media/images/card.webp")).status, 503);
  assert.equal((await h.api("/api/media/catalog")).status, 503);
  assert.equal((await h.api("/__control", "POST",
    {expected_generation: 6, next_generation: 7, mode: "v2"})).status, 409);
  const deletes = h.events.filter(event => event.startsWith("kv:delete:"));
  assert.equal((await h.api("/__media", "POST", collect())).status, 202);
  assert.deepEqual(h.events.filter(event => event.startsWith("kv:delete:")), deletes);
});

test("GC 오류는 재시도 가능하지만 진행 중 writer·중복 GC·오래된 세대를 수거하지 않는다", async () => {
  const h = harness();
  h.kv.pauseOnKey = "catalog/g-7.json";
  h.kv.started = deferred();
  h.kv.resume = deferred();
  const writer = h.api("/__media", "POST", upsert());
  await h.kv.started.promise;
  assert.equal((await h.api("/__media", "POST", collect())).status, 409);
  assert.equal(h.events.some(event => event.startsWith("kv:delete:")), false);
  assert.equal((await h.api("/__media", "POST", remove())).status, 202);
  h.kv.resume.release();
  assert.equal((await writer).status, 409);
  assert.equal((await h.api("/__media", "POST", collect())).status, 409);
  assert.equal((await h.api("/__media", "POST", collect(7), "wrong-token")).status, 403);
  h.kv.failDelete = true;
  assert.equal((await h.api("/__media", "POST", collect(7))).status, 503);
  h.kv.failDelete = false;
  const started = deferred();
  const resume = deferred();
  const originalDelete = h.kv.delete.bind(h.kv);
  h.kv.delete = async key => {
    if (key === "catalog/g-7.json") {
      started.release();
      await resume.promise;
    }
    return originalDelete(key);
  };
  const gc = h.api("/__media", "POST", collect(7));
  await started.promise;
  assert.equal((await h.api("/__media", "POST", collect(7))).status, 409);
  resume.release();
  assert.equal((await gc).status, 202);
  assert.equal(h.storage.get("media_emergency").id, "card");
  assert.equal(h.storage.get("state").mode, "blocked");
  assert.equal((await h.api("/api/media/catalog")).status, 503);
});

test("GC는 기존 pending 형식·손상 원장·정상 게시 세대를 삭제하지 않는다", async () => {
  const legacy = harness();
  legacy.storage.data.set("state", {generation: 6, barrier: 6, mode: "blocked"});
  legacy.storage.data.set("media_pending", {blocked_generation: 6, publish_generation: 7});
  assert.equal((await legacy.api("/__media", "POST", collect())).status, 503);
  assert.equal(legacy.events.some(event => event.startsWith("kv:delete:")), false);

  const corrupted = harness();
  corrupted.kv.failPutKey = "catalog/g-7.json";
  assert.equal((await corrupted.api("/__media", "POST", upsert())).status, 503);
  corrupted.storage.data.set("media_catalog_sha256", "0".repeat(64));
  assert.equal((await corrupted.api("/__media", "POST", collect())).status, 503);
  assert.equal(corrupted.events.some(event => event.startsWith("kv:delete:")), false);

  const published = harness();
  assert.equal((await published.api("/__media", "POST", upsert())).status, 200);
  assert.equal((await published.api("/__media", "POST", collect(7))).status, 409);
  assert.equal((await published.api("/api/media/images/card.webp")).status, 200);
  assert.ok(published.kv.data.has("catalog/g-7.json"));
});
