import test from "node:test";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {mkdtemp, rm, readFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {CANONICAL_URL, CRON} from "../src/monitor.mjs";

// 이미 설치된 Wrangler의 Miniflare를 재사용하며 실제 외부 통신은 전부 차단한다.
const require = createRequire(process.env.SP10_WRANGLER_PACKAGE ?? import.meta.url);
const {Miniflare, convertV4MiniflareOptions, Response: LocalResponse} = require("miniflare");
const src = fileURLToPath(new URL("../src/", import.meta.url));
const workerSource = await readFile(join(src, "worker.mjs"), "utf8");
const fixture = await readFile(new URL("../../evidence/pages-ci-deploy-001/candidate/index.html", import.meta.url));
const secret = "A".repeat(43);
const webhook = "https://discord.com/api/webhooks/" + "1".repeat(18) + "/" + "B".repeat(40);

test("실제 로컬 RPC·SQLite DO: 인증, 장애/복구, 중복 및 재기동 지속성", async () => {
  const dir = await mkdtemp(join(tmpdir(), "sp10-monitor-local-"));
  let mf, sends = 0, probes = 0, pageHealthy = true, ackMode = "ok";
  const blockedUrls = [];
  let onDelivery, releaseDelivery;
  const makeRuntime = (verified = true) => new Miniflare({...convertV4MiniflareOptions({
    host: "127.0.0.1", port: 0, unsafeTriggerHandlers: true,
    workers: [{
      name: "monitor", modulesRoot: src, modules: ["worker.mjs", "monitor.mjs", "admin.mjs"].map(name => ({type: "ESModule", path: join(src, name),
        ...(name === "worker.mjs" && verified ? {contents: workerSource.replaceAll("identityEvidence);", "identityEvidence, async evidence => evidence === 'fixture' ? {authorized: true, subject: 'synthetic-operator'} : null);")} : {})})),
      compatibilityDate: "2026-12-02", durableObjects: {ALERT_STATE: {className: "AlarmState", useSQLite: true}},
      bindings: {SP10_MONITOR_ADMIN_SECRET: secret, DISCORD_WEBHOOK_URL: webhook},
      outboundService: async request => {
        if (request.url === CANONICAL_URL && request.method === "GET") {
          probes++;
          return new LocalResponse(pageHealthy ? fixture : "synthetic failure", {status: pageHealthy ? 200 : 503});
        }
        if (request.url === webhook + "?wait=true" && request.method === "POST") {
          sends++;
          if (ackMode === "hold") {
            await new Promise(resolve => {releaseDelivery = resolve; onDelivery();});
          }
          return new LocalResponse(ackMode === "ok" ? JSON.stringify({id: "2".repeat(18)}) : "unconfirmed",
            {status: ackMode === "ok" ? 200 : 503});
        }
        blockedUrls.push("blocked");
        return new LocalResponse(null, {status: 503});
      },
    }, {
      name: "caller", modules: true, compatibilityDate: "2026-12-02",
      script: `export default { async fetch(request, env) {
        const {credential, operation, review} = await request.json();
        try {
          const result = operation === "read" ? await env.ADMIN.readState(credential, "fixture")
            : await env.ADMIN.reconcile(credential, review, "fixture");
          return Response.json(result);
        } catch (error) {
          return Response.json({error: error.message === "admin_unauthorized" ? "admin_unauthorized" : "admin_failed"}, {status: 403});
        }
      } };`,
      serviceBindings: {ADMIN: {name: "monitor", entrypoint: "MonitorAdmin"}},
      outboundService: () => { throw Error("unexpected_outbound"); },
    }],
  }), resourcePersistencePath: dir});
  const connect = async (verified = true) => {
    mf = makeRuntime(verified);
    const caller = await mf.getWorker("caller");
    const invoke = async (operation, credential, review) => {
      const response = await caller.fetch("http://internal.invalid/", {
        method: "POST", body: JSON.stringify({operation, credential, review}),
      });
      const result = await response.json();
      if (!response.ok) throw Error(result.error);
      return result;
    };
    const ADMIN = {readState: credential => invoke("read", credential),
      reconcile: (credential, review) => invoke("reconcile", credential, review)};
    const worker = await mf.getWorker("monitor");
    const namespace = await mf.getDurableObjectNamespace("ALERT_STATE", "monitor");
    const stub = namespace.get(namespace.idFromName("sp10-synthetic-pages"));
    return {ADMIN, worker, stub};
  };
  const observe = async (stub, observed, at) => {
    const reply = await stub.fetch("https://internal.invalid/observe", {
      method: "POST", body: JSON.stringify({observed, at}),
    });
    return reply.json();
  };
  try {
    // 실제 배포용 원본에는 검증기가 없으므로 올바른 공유 Secret도 거부한다.
    let {ADMIN, worker, stub} = await connect(false);
    await assert.rejects(() => ADMIN.readState(secret), /admin_failed/);
    await assert.rejects(() => ADMIN.reconcile(secret, {}), /admin_failed/);
    assert.equal(sends, 0);
    await mf.dispose(); mf = undefined;
    ({ADMIN, worker, stub} = await connect());
    assert.equal((await worker.fetch("https://internal.invalid/admin")).status, 404);
    assert.equal((await stub.fetch("https://internal.invalid/admin")).status, 404);
    await assert.rejects(async () => ADMIN.readState("B".repeat(43)), /admin_unauthorized/);
    await assert.rejects(async () => ADMIN.reconcile(undefined, {}), /admin_unauthorized/);
    assert.deepEqual(await ADMIN.readState(secret), {status: "NOT_INITIALIZED"});
    assert.equal((await observe(stub, "healthy", 100)).transition, "none");
    assert.equal((await observe(stub, "down", 130)).transition, "incident");
    assert.equal((await observe(stub, "down", 160)).transition, "none");
    assert.equal((await observe(stub, "healthy", 190)).transition, "recovered");
    assert.equal(sends, 2);
    ackMode = "fail";
    assert.equal((await observe(stub, "down", 220)).status, "BLOCKED_PENDING_ACK");
    assert.equal(sends, 3);
    const pending = await ADMIN.readState(secret);
    assert.deepEqual(pending, {status: "PASS", health: "healthy", lastAt: 220, lastAlertAt: 190,
      pending: {from: "healthy", to: "down", at: 220}, reviewCount: 0});
    await mf.dispose(); mf = undefined;
    ({ADMIN, stub} = await connect());
    assert.deepEqual(await ADMIN.readState(secret), pending);
    assert.equal((await observe(stub, "down", 250)).status, "BLOCKED_PENDING_ACK");
    assert.equal(sends, 3);
    const review = {at: 220, reviewedAt: 300, to: "down", decision: "confirmed_delivered",
      evidence: "2".repeat(18)};
    await assert.rejects(async () => ADMIN.reconcile("B".repeat(43), review), /admin_unauthorized/);
    assert.deepEqual(await ADMIN.readState(secret), pending);
    assert.equal((await ADMIN.reconcile(secret, {...review, at: 221})).status, "BLOCKED_STALE_REVIEW");
    assert.equal((await ADMIN.reconcile(secret, review)).status, "PASS");
    assert.equal((await ADMIN.reconcile(secret, review)).status, "BLOCKED_NO_PENDING");
    assert.equal((await observe(stub, "down", 250)).transition, "none");
    assert.equal(sends, 3);
    const reviewed = await ADMIN.readState(secret);
    assert.deepEqual(reviewed, {status: "PASS", health: "down", lastAt: 250, lastAlertAt: 220,
      pending: null, reviewCount: 1});
    await mf.dispose(); mf = undefined;
    ({ADMIN, stub} = await connect());
    assert.deepEqual(await ADMIN.readState(secret), reviewed);
    ackMode = "ok";
    assert.equal((await observe(stub, "healthy", 280)).transition, "recovered");
    assert.equal((await observe(stub, "healthy", 310)).transition, "none");
    assert.equal(sends, 4);
    // 실제 scheduled 핸들러까지 실행하되 Pages/Discord 요청은 전부 로컬 대역으로만 전달한다.
    const tick = async at => {
      const url = new URL("http://localhost/cdn-cgi/local/scheduled");
      url.searchParams.set("cron", CRON);
      url.searchParams.set("time", String(at));
      const response = await mf.dispatchFetch(url.href);
      assert.equal(response.status, 200, await response.text());
    };
    pageHealthy = false;
    await tick(340);
    assert.equal((await ADMIN.readState(secret)).health, "down");
    await tick(370);
    assert.equal(sends, 5);
    pageHealthy = true;
    await tick(400);
    assert.equal((await ADMIN.readState(secret)).health, "healthy");
    assert.equal(sends, 6);
    assert.equal(probes, 6);
    // ACK가 도착하기 전에 관리 검토나 다음 관측으로 원장을 덮어쓰지 않는다.
    ackMode = "hold";
    const deliveryStarted = new Promise(resolve => {onDelivery = resolve;});
    const ongoing = observe(stub, "down", 430);
    await deliveryStarted;
    try {
      assert.deepEqual((await ADMIN.readState(secret)).pending, {from: "healthy", to: "down", at: 430});
      assert.equal((await ADMIN.reconcile(secret, {...review, at: 430, reviewedAt: 500})).status, "BLOCKED_BUSY");
      assert.equal((await observe(stub, "down", 460)).status, "BLOCKED_BUSY");
    } finally {
      ackMode = "ok";
      releaseDelivery();
    }
    assert.equal((await ongoing).transition, "incident");
    assert.equal((await ADMIN.readState(secret)).pending, null);
    assert.equal(sends, 7);
    assert.deepEqual(blockedUrls, []);
  } finally {
    if (mf) await mf.dispose();
    await rm(dir, {recursive: true, force: true});
  }
});
