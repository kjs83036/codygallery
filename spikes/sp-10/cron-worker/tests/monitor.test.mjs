import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, resolve} from "node:path";
import {
  CANONICAL_URL, CRON, PINNED_SHA256, MAX_BYTES, PROBE_USER_AGENT,
  validateWebhook, probeOnce, probeTwice, deliverDiscord, recordObservation,
  reconcilePending, readMonitorState,
} from "../src/monitor.mjs";

import {callMonitorAdmin} from "../src/admin.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const fixture = readFileSync(resolve(ROOT,
  "evidence/pages-ci-deploy-001/candidate/index.html"));
const WEBHOOK = "https://discord.com/api/webhooks/" +
  "1".repeat(18) + "/" + "A".repeat(40);
const ack = () => new Response(JSON.stringify({id: "2".repeat(18)}), {status: 200});
const healthy = () => new Response(fixture, {status: 200});
const unhealthy = () => new Response("invalid", {status: 200});

class MemoryStorage {
  constructor() { this.map = new Map(); }
  async get(key) { return structuredClone(this.map.get(key)); }
  async put(key, value) { this.map.set(key, structuredClone(value)); }
}

test("고정 합성 URL·고정 SHA·UTC cron은 변경되지 않는다", () => {
  assert.equal(CANONICAL_URL, "https://codygallery-sp10-20261130a.pages.dev/");
  assert.equal(PINNED_SHA256.length, 64);
  assert.equal(CRON, "17,47 * * * *");
});

test("정상 응답은 본문 SHA까지 일치해야 한다", async () => {
  const result = await probeOnce(async (url, options) => {
    assert.equal(url, CANONICAL_URL);
    assert.equal(options.redirect, "manual");
    assert.equal(options.cache, "no-store");
    assert.equal(options.headers["User-Agent"], PROBE_USER_AGENT);
    assert.ok(options.signal instanceof AbortSignal);
    return healthy();
  });
  assert.deepEqual(result, {healthy: true, reason: "pinned_body"});
});

test("Pages가 기본 자동화 User-Agent를 거부해도 명시 헤더로 정상 판정한다", async () => {
  const result = await probeOnce(async (_url, options) =>
    options.headers["User-Agent"] === PROBE_USER_AGENT
      ? healthy() : new Response("blocked", {status: 403}));
  assert.deepEqual(result, {healthy: true, reason: "pinned_body"});
});

test("본문 변조·HTTP 503·302 우회·네트워크 오류를 모두 장애로 판정한다", async () => {
  for (const fetcher of [
    async () => unhealthy(),
    async () => new Response("error", {status: 503}),
    async () => new Response(null, {status: 302, headers: {Location: "http://127.0.0.1/"}}),
    async () => {throw Error("network_exception");},
  ]) {
    assert.equal((await probeOnce(fetcher)).healthy, false);
  }
});

test("과대 Content-Length 또는 실제 스트림은 제한을 초과할 수 없다", async () => {
  const header = await probeOnce(async () =>
    new Response("x", {headers: {"content-length": String(MAX_BYTES + 1)}}));
  const streamed = await probeOnce(async () =>
    new Response(new Uint8Array(MAX_BYTES + 1)));
  assert.equal(header.reason, "probe_failed");
  assert.equal(streamed.reason, "probe_failed");
});

test("둘 중 하나만 실패한 조회는 상태 전환 불확정이다", async () => {
  let n = 0;
  let wait = 0;
  const result = await probeTwice(async () => ++n === 1 ? healthy() : unhealthy(),
    crypto.subtle.digest.bind(crypto.subtle), async ms => {wait = ms;});
  assert.equal(result.health, "inconclusive");
  assert.equal(n, 2);
  assert.equal(wait, 2000);
});

test("웹훅 URL은 정확한 공식 호스트와 경로만 허용한다", () => {
  assert.equal(validateWebhook(WEBHOOK), WEBHOOK);
  for (const item of [
    "", "http://discord.com/api/webhooks/" + "1".repeat(18) + "/" + "a".repeat(40),
    WEBHOOK + "?x=1", WEBHOOK + "#fragment",
    WEBHOOK.replace("discord.com", "discord.com.attacker.invalid"),
    WEBHOOK.replace("discord.com", "discordapp.com"),
    "https://user@discord.com/api/webhooks/" + "1".repeat(18) + "/" + "A".repeat(40),
  ]) assert.throws(() => validateWebhook(item));
});

test("Discord는 wait=true POST와 유효한 id ACK만 성공이다", async () => {
  let calls = 0;
  const result = await deliverDiscord(WEBHOOK, "down", async (url, options) => {
    calls++;
    assert.equal(url, WEBHOOK + "?wait=true");
    assert.equal(options.redirect, "manual");
    assert.equal(options.method, "POST");
    assert.match(JSON.parse(options.body).content, /합성 감시/);
    return ack();
  });
  assert.deepEqual(result, {acknowledged: true, reason: "acknowledged"});
  assert.equal(calls, 1);
  assert.equal((await deliverDiscord(WEBHOOK, "down", async () =>
    new Response("rate-limited", {status: 429}))).acknowledged, false);
  assert.equal((await deliverDiscord(WEBHOOK, "down", async () =>
    new Response(JSON.stringify({id: "bad"}), {status: 200}))).acknowledged, false);
});

test("최초 정상·반복 정상은 Discord 전송을 하지 않는다", async () => {
  const storage = new MemoryStorage();
  const sent = [];
  const post = async (...args) => {sent.push(args); return ack();};
  assert.equal((await recordObservation(storage, "healthy", 100, WEBHOOK, post)).transition, "none");
  assert.equal((await recordObservation(storage, "healthy", 200, WEBHOOK, post)).transition, "none");
  assert.equal(sent.length, 0);
});

test("두 번 장애 확인→중복 억제→복구 알림만 각각 한 번", async () => {
  const storage = new MemoryStorage();
  let sent = 0;
  const post = async () => {sent++; return ack();};
  await recordObservation(storage, "healthy", 100, WEBHOOK, post);
  assert.equal((await recordObservation(storage, "down", 130, WEBHOOK, post)).transition, "incident");
  assert.equal((await recordObservation(storage, "down", 160, WEBHOOK, post)).transition, "none");
  assert.equal((await recordObservation(storage, "healthy", 190, WEBHOOK, post)).transition, "recovered");
  assert.equal((await recordObservation(storage, "healthy", 220, WEBHOOK, post)).transition, "none");
  assert.equal(sent, 2);
  assert.equal((await storage.get("monitor-state")).health, "healthy");
});

test("처음 관측한 상태가 장애일 때만 장애 알림을 전송한다", async () => {
  const storage = new MemoryStorage();
  let sent = 0;
  assert.equal((await recordObservation(storage, "down", 100, WEBHOOK,
    async () => {sent++; return ack();})).transition, "incident");
  assert.equal(sent, 1);
});

test("불확정 1:1과 오래된 동일 이벤트는 상태를 바꾸지 않는다", async () => {
  const storage = new MemoryStorage();
  const sent = [];
  await recordObservation(storage, "healthy", 100, WEBHOOK, (...a) => sent.push(a));
  assert.equal((await recordObservation(storage, "inconclusive", 200, WEBHOOK)).status, "INCONCLUSIVE");
  assert.equal((await recordObservation(storage, "down", 200, WEBHOOK)).status, "STALE");
  assert.equal(sent.length, 0);
});

test("ACK 불확실 시 영구 pending으로 자동 중복 전송을 차단한다", async () => {
  const storage = new MemoryStorage();
  let sent = 0;
  const post = async () => {sent++; throw Error("network timeout after POST");};
  await recordObservation(storage, "healthy", 100, WEBHOOK, post);
  const first = await recordObservation(storage, "down", 130, WEBHOOK, post);
  const second = await recordObservation(storage, "down", 160, WEBHOOK, post);
  assert.equal(first.status, "BLOCKED_PENDING_ACK");
  assert.equal(second.status, "BLOCKED_PENDING_ACK");
  assert.equal(sent, 1);
  assert.equal((await storage.get("monitor-state")).health, "healthy");
  assert.equal((await storage.get("monitor-state")).pending.to, "down");
});

test("관리자가 Discord 메시지 ID를 확인한 pending만 재발송 없이 수동 해소한다", async () => {
  const storage = new MemoryStorage();
  let attempts = 0;
  await recordObservation(storage, "healthy", 100, WEBHOOK);
  await recordObservation(storage, "down", 130, WEBHOOK, async () => {
    attempts++;
    throw Error("ack_lost_after_send");
  });
  assert.deepEqual(await reconcilePending(storage, {
    at: 130, reviewedAt: 200, to: "down", decision: "confirmed_delivered",
    reviewer: "operator-1", evidence: "3".repeat(18),
  }), {status: "PASS", decision: "confirmed_delivered"});
  const state = await storage.get("monitor-state");
  assert.equal(state.health, "down");
  assert.equal(state.pending, null);
  assert.equal(state.lastAlertAt, 130);
  assert.equal(state.reviewHistory.length, 1);
  assert.equal((await recordObservation(storage, "down", 160, WEBHOOK,
    async () => {attempts++; return ack();})).transition, "none");
  assert.equal(attempts, 1);
});

test("미전달 수동 종결에는 운영자 후속 조치 증거가 필수이며 자동 재전송하지 않는다", async () => {
  const storage = new MemoryStorage();
  let attempts = 0;
  await recordObservation(storage, "healthy", 100, WEBHOOK);
  await recordObservation(storage, "down", 130, WEBHOOK, async () => {
    attempts++;
    return new Response("unconfirmed", {status: 429});
  });
  const review = {at: 130, reviewedAt: 200, to: "down", decision: "handled_without_delivery",
    reviewer: "operator-1", evidence: "incident acknowledged manually"};
  await assert.rejects(() => reconcilePending(storage, review), /review_invalid/);
  assert.equal((await storage.get("monitor-state")).pending.at, 130);
  assert.deepEqual(await reconcilePending(storage, {...review, manualIncidentHandled: true}),
    {status: "PASS", decision: "handled_without_delivery"});
  assert.equal((await storage.get("monitor-state")).lastAlertAt, null);
  assert.equal((await recordObservation(storage, "down", 160, WEBHOOK,
    async () => {attempts++; return ack();})).transition, "none");
  assert.equal(attempts, 1);
});

test("서로 다른 사건의 검토·잘못된 메시지 ID·해소된 사건의 재검토는 상태를 바꾸지 않는다", async () => {
  const storage = new MemoryStorage();
  await recordObservation(storage, "healthy", 100, WEBHOOK);
  await recordObservation(storage, "down", 130, WEBHOOK,
    async () => new Response("unconfirmed", {status: 503}));
  const valid = {at: 130, reviewedAt: 200, to: "down", decision: "confirmed_delivered",
    reviewer: "operator-1", evidence: "4".repeat(18)};
  await assert.rejects(() => reconcilePending(storage, {...valid, evidence: "invalid"}),
    /review_invalid/);
  assert.equal((await reconcilePending(storage, {...valid, at: 131})).status,
    "BLOCKED_STALE_REVIEW");
  assert.equal((await reconcilePending(storage, {...valid, to: "healthy"})).status,
    "BLOCKED_STALE_REVIEW");
  assert.equal((await storage.get("monitor-state")).pending.at, 130);
  assert.equal((await reconcilePending(storage, valid)).status, "PASS");
  assert.equal((await reconcilePending(storage, valid)).status, "BLOCKED_NO_PENDING");
  assert.equal((await storage.get("monitor-state")).reviewHistory.length, 1);
});

test("손상되거나 부분 유실된 영속 원장은 발송 전 차단한다", async () => {
  const storage = new MemoryStorage();
  storage.map.set("monitor-state", {health: "healthy", lastAt: 100});
  let sent = 0;
  await assert.rejects(
    () => recordObservation(storage, "down", 130, WEBHOOK,
      async () => {sent++; return ack();}),
    /monitor_state_invalid/,
  );
  assert.equal(sent, 0);
});

test("잘못된 웹훅·관측·시각은 외부 요청/상태 작성 전에 거부한다", async () => {
  const storage = new MemoryStorage();
  for (const args of [
    ["down", 100, ""], ["invalid", 100, WEBHOOK], ["down", -1, WEBHOOK],
  ]) await assert.rejects(() => recordObservation(storage, ...args));
  assert.equal(storage.map.size, 0);
});

test("Cron과 원장 리소스는 무료 후보·비공개 엔드포인트 규칙을 유지한다", () => {
  const config = JSON.parse(readFileSync(resolve(ROOT, "cron-worker/wrangler.jsonc"), "utf8"));
  assert.equal(config.workers_dev, false);
  assert.equal(config.preview_urls, false);
  assert.deepEqual(config.triggers.crons, [CRON]);
  assert.equal(config.exports.AlarmState.storage, "sqlite");
  assert.equal(config.durable_objects.bindings[0].name, "ALERT_STATE");
  assert.ok(!JSON.stringify(config).includes("DISCORD_WEBHOOK_URL"));
});

// 합성 자격증명만 사용한다. 실제 Secret은 읽거나 출력하지 않는다.
test("관리자 읽기는 미초기화 원장을 생성하지 않고 손상 상태는 차단한다", async () => {
  const storage = new MemoryStorage();
  assert.deepEqual(await readMonitorState(storage), {status: "NOT_INITIALIZED"});
  assert.equal(storage.map.size, 0);
  await storage.put("monitor-state", {health: "healthy"});
  await assert.rejects(() => readMonitorState(storage), /monitor_state_invalid/);
});

test("관리 Secret 누락·오류·형식 위반은 읽기 및 검토 호출 전에 차단한다", async () => {
  const secret = "A".repeat(43);
  let calls = 0;
  const env = {SP10_MONITOR_ADMIN_SECRET: secret, ALERT_STATE: {
    getByName() { calls++; throw Error("unexpected_binding_access"); },
  }};
  for (const operation of ["read", "reconcile"]) {
    for (const credential of [undefined, null, "", "A".repeat(42), "B".repeat(43), {}, secret + "!"]) {
      await assert.rejects(() => callMonitorAdmin(env, credential, operation), /admin_unauthorized/);
    }
    await assert.rejects(() => callMonitorAdmin({...env, SP10_MONITOR_ADMIN_SECRET: undefined},
      secret, operation), /admin_unauthorized/);
  }
  await assert.rejects(() => callMonitorAdmin(env, secret, "unknown"), /admin_operation_invalid/);
  assert.equal(calls, 0);
});

test("인증된 읽기와 검토는 기존 고정 DO로만 전달하고 검토 증거 원문은 반환하지 않는다", async () => {
  const storage = new MemoryStorage();
  const secret = "A".repeat(43);
  let calls = 0, sends = 0;
  const env = {SP10_MONITOR_ADMIN_SECRET: secret, ALERT_STATE: {getByName(name) {
    assert.equal(name, "sp10-synthetic-pages");
    calls++;
    return {readMonitorState: () => readMonitorState(storage),
      reconcileReviewedPending: review => reconcilePending(storage, review)};
  }}};
  await recordObservation(storage, "healthy", 100, WEBHOOK);
  await recordObservation(storage, "down", 130, WEBHOOK, async () => {
    sends++; return new Response("unconfirmed", {status: 503});
  });
  const verify = async evidence => evidence === "fixture" ? {authorized: true, subject: "operator-1"} : null;
  const before = await storage.get("monitor-state");
  assert.deepEqual(await callMonitorAdmin(env, secret, "read", undefined, "fixture", verify), {status: "PASS", health: "healthy",
    lastAt: 130, lastAlertAt: null, pending: {from: "healthy", to: "down", at: 130}, reviewCount: 0});
  assert.deepEqual(await storage.get("monitor-state"), before);
  const review = {at: 130, reviewedAt: 200, to: "down", decision: "confirmed_delivered",
    evidence: "4".repeat(18)};
  assert.equal((await callMonitorAdmin(env, secret, "reconcile", review, "fixture", verify)).status, "PASS");
  assert.equal((await callMonitorAdmin(env, secret, "reconcile", review, "fixture", verify)).status, "BLOCKED_NO_PENDING");
  assert.deepEqual(await callMonitorAdmin(env, secret, "read", undefined, "fixture", verify), {status: "PASS", health: "down",
    lastAt: 130, lastAlertAt: 130, pending: null, reviewCount: 1});
  assert.equal(calls, 4);
  assert.equal(sends, 1);
});


test("원격 조회와 발송 전 원장의 사건 시각 및 상태 일관성을 검사한다", async () => {
  const base = {health: "healthy", lastAt: 100, lastAlertAt: null, pending: null};
  for (const invalid of [
    {...base, lastAlertAt: 101},
    {...base, pending: {from: "down", to: "healthy", at: 100}},
    {...base, pending: {from: "healthy", to: "healthy", at: 100}},
    {...base, pending: {from: "healthy", to: "down", at: -1}},
    {...base, pending: {from: "healthy", to: "down", at: 99}},
    {...base, pending: {from: "healthy", to: "down", at: 101}},
  ]) {
    const storage = new MemoryStorage();
    await storage.put("monitor-state", invalid);
    let sent = 0;
    await assert.rejects(() => readMonitorState(storage), /monitor_state_invalid/);
    await assert.rejects(() => recordObservation(storage, "down", 200, WEBHOOK,
      async () => {sent++; return ack();}), /monitor_state_invalid/);
    assert.deepEqual(await storage.get("monitor-state"), invalid);
    assert.equal(sent, 0);
  }
});

test("검증된 신원만 reviewer로 결속하고 미설정·위조·거부는 DO 접근 전에 차단한다", async () => {
  const secret = "A".repeat(43);
  let calls = 0, received;
  const env = {SP10_MONITOR_ADMIN_SECRET: secret, ALERT_STATE: {getByName() {
    calls++; return {reconcileReviewedPending(review) {received = review; return {status: "PASS"};}};
  }}};
  const review = {at: 130, to: "down"};
  const verify = async (evidence, operation) => evidence === "fixture" && operation === "reconcile"
    ? {authorized: true, subject: "verified-operator"} : null;
  await assert.rejects(() => callMonitorAdmin(env, secret, "read"), /admin_identity_unconfigured/);
  for (const proof of [undefined, {authorized: true, subject: "forged"}, "wrong"])
    await assert.rejects(() => callMonitorAdmin(env, secret, "reconcile", review, proof, verify), /admin_identity_unauthorized/);
  for (const verifier of [async () => ({authorized: false, subject: "operator"}), async () => ({authorized: true, subject: "bad name"}), async () => {throw Error("failure");}])
    await assert.rejects(() => callMonitorAdmin(env, secret, "reconcile", review, "fixture", verifier), /admin_identity_unauthorized/);
  await assert.rejects(() => callMonitorAdmin(env, secret, "reconcile", {...review, reviewer: "forged"}, "fixture", verify), /admin_review_invalid/);
  assert.equal(calls, 0);
  assert.equal((await callMonitorAdmin(env, secret, "reconcile", review, "fixture", verify)).status, "PASS");
  assert.equal(received.reviewer, "verified-operator");
  assert.equal(calls, 1);
});
