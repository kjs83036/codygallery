import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createServer} from "node:http";
import {once} from "node:events";
import test from "node:test";
import {handlePublicFetch} from "../src/public-gate.mjs";

const SAFE = {generation: 5, barrier: 4, mode: "v2"};
const BLOCKED = {generation: 6, barrier: 6, mode: "blocked"};
const BYTES = Uint8Array.from([82, 73, 70, 70, 4, 0, 0, 0, 87, 69, 66, 80, 2, 4, 6, 8]);
const SHA = createHash("sha256").update(BYTES).digest("hex");

test("127.0.0.1 실제 HTTP에서 비공개 카탈로그→이미지→삭제→차단 경로를 순서대로 검증", async () => {
  let safety = SAFE;
  let items = [{
    id: "synth", title: "격리 합성", href: "https://example.com/p",
    image: "/api/media/images/synth.webp", sha256: SHA, published_generation: 5,
  }];
  const env = {
    SAFETY: {getByName: () => ({fetch: async () => new Response(JSON.stringify(safety))})},
    PRIVATE_MEDIA: {get: async key => {
      if (key === "catalog/latest.json") {
        const raw = JSON.stringify({generation: 5, items});
        return {size: Buffer.byteLength(raw), text: async () => raw};
      }
      if (key === "images/synth.webp") {
        return {size: BYTES.length, httpMetadata: {contentType: "image/webp"},
          arrayBuffer: async () => Uint8Array.from(BYTES).buffer};
      }
      return null;
    }},
  };
  const server = createServer(async (req, res) => {
    try {
      const response = await handlePublicFetch(
        new Request(`http://127.0.0.1${req.url}`, {method: req.method}), env);
      res.writeHead(response.status, Object.fromEntries(response.headers));
      res.end(Buffer.from(await response.arrayBuffer()));
    } catch {
      res.writeHead(500);
      res.end();
    }
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  const base = `http://127.0.0.1:${address.port}`;
  try {
    let response = await fetch(base + "/api/media/catalog", {cache: "no-store"});
    assert.equal(response.status, 200);
    assert.match(response.headers.get("cache-control"), /^no-store/);
    assert.equal((await response.json()).items.length, 1);

    response = await fetch(base + "/api/media/images/synth.webp", {cache: "no-store"});
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("content-type"), "image/webp");
    assert.deepEqual(new Uint8Array(await response.arrayBuffer()), BYTES);

    // 비공개 이미지 객체는 남겨도 최신 목록에서 빠지면 더 이상 공개되지 않는다.
    items = [];
    response = await fetch(base + "/api/media/images/synth.webp", {cache: "no-store"});
    assert.equal(response.status, 404);
    assert.match(response.headers.get("cache-control"), /^no-store/);

    safety = BLOCKED;
    response = await fetch(base + "/api/media/catalog", {cache: "no-store"});
    assert.equal(response.status, 503);
    assert.equal(await response.text(), "maintenance");
  } finally {
    server.closeAllConnections();
    server.close();
    await once(server, "close");
  }
});
