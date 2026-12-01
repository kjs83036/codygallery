import assert from "node:assert/strict";
import test from "node:test";
import {handlePublicFetch} from "../src/public-gate.mjs";

const BASE = "https://synthetic.invalid";
const V1 = {generation: 1, barrier: 0, mode: "v1"};
const BLOCKED = {generation: 2, barrier: 2, mode: "blocked"};
const V2 = {generation: 5, barrier: 4, mode: "v2"};
const OLD = "SP04-GATE-SYNTHETIC-DELETE-CANDIDATE";

function request(path, init) {
  return new Request(BASE + path, init);
}

function fakeEnv(state, status = 200) {
  return {
    SAFETY: {
      getByName(name) {
        assert.equal(name, "sp04-gate-only");
        return {
          fetch: async () => new Response(JSON.stringify(state), {status}),
        };
      },
    },
  };
}

async function read(response) {
  return {status: response.status, body: await response.text(),
    cache: response.headers.get("Cache-Control"),
    generation: response.headers.get("X-Synthetic-Safety-Generation")};
}

test("공개 V1→차단→V2 순서에서 동적 카탈로그와 삭제 이미지가 재노출되지 않는다", async () => {
  const before = await read(await handlePublicFetch(request("/api/catalog"), fakeEnv(V1)));
  assert.equal(before.status, 200);
  assert.match(before.body, /example.com\/project-1/);
  assert.equal(before.generation, "1");

  for (const path of ["/api/catalog", "/api/images/card.svg", "/catalog.json", "/gallery/"]) {
    const blocked = await read(await handlePublicFetch(request(path), fakeEnv(BLOCKED)));
    assert.equal(blocked.status, 503, path);
    assert.equal(blocked.body, "maintenance");
    assert.equal(blocked.generation, null);
    assert.match(blocked.cache, /^no-store/);
  }

  const safe = await read(await handlePublicFetch(request("/api/catalog"), fakeEnv(V2)));
  assert.equal(safe.status, 200);
  assert.equal(safe.body, '{"version":"v2","items":[]}');
  assert.equal(safe.generation, "5");
  const image = await read(await handlePublicFetch(request("/api/images/card.svg"), fakeEnv(V2)));
  assert.equal(image.status, 404);
  assert.equal(image.body, "not found");
  assert.equal(image.generation, "5");
  for (const item of [safe, image]) {
    assert.match(item.cache, /^no-store/);
    assert.equal(item.body.includes(OLD), false);
  }
});

test("DO 바인딩 누락·조회 예외·오류 상태·손상된 서명 없는 상태는 모두 503으로 닫는다", async () => {
  const broken = [
    undefined,
    {},
    {SAFETY: {getByName: () => null}},
    {SAFETY: {getByName: () => { throw new Error("binding_error"); }}},
    {SAFETY: {getByName: () => ({fetch: async () => { throw new Error("do_unavailable"); }})}},
    fakeEnv(V2, 503),
    fakeEnv(null),
    fakeEnv({generation: 5, barrier: 0, mode: "v2"}),
    fakeEnv({...V1, generation: 5}),
    fakeEnv({...V2, generation: "5"}),
  ];
  for (const env of broken) {
    for (const path of ["/api/catalog", "/api/images/card.svg"]) {
      const result = await read(await handlePublicFetch(request(path), env));
      assert.equal(result.status, 503, path);
      assert.equal(result.body, "maintenance");
      assert.equal(result.generation, null);
      assert.match(result.cache, /^no-store/);
      assert.equal(result.body.includes(OLD), false);
    }
  }
});

test("권한 없는 제어·외부 경로·비 GET 요청은 내부 상태를 변경하지 않는다", async () => {
  let forwarded = 0;
  const token = "x".repeat(48);
  const env = {
    CONTROL_TOKEN: token,
    SAFETY: {
      getByName() {
        return {fetch: async () => {
          forwarded++;
          return new Response('{"generation":6}', {status: 200});
        }};
      },
    },
  };
  const bad = [
    [request("/__control"), 405],
    [request("/__control", {method: "POST", body: "{}"}), 403],
    [request("/__control", {method: "POST", body: "{}", headers: {Authorization: "Bearer invalid"}}), 403],
    [request("/api/unknown"), 404],
    [request("/api/catalog", {method: "POST"}), 404],
    [request("/not-public/asset.svg"), 404],
  ];
  for (const [input, expected] of bad) {
    const result = await read(await handlePublicFetch(input, env));
    assert.equal(result.status, expected);
    assert.match(result.cache, /^no-store/);
  }
  assert.equal(forwarded, 0);
  const approved = await handlePublicFetch(request("/__control", {
    method: "POST", body: JSON.stringify({expected_generation: 5, next_generation: 6, mode: "blocked"}),
    headers: {Authorization: `Bearer ${token}`},
  }), env);
  assert.equal(approved.status, 200);
  assert.equal(forwarded, 1);
});
