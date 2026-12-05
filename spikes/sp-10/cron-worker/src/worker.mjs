import {DurableObject, WorkerEntrypoint} from "cloudflare:workers";
import {CRON, probeTwice, recordObservation, reconcilePending, readMonitorState, validateWebhook} from "./monitor.mjs";
import {callMonitorAdmin} from "./admin.mjs";

// 공개 fetch와 분리된 서비스 바인딩 전용 RPC.
export class MonitorAdmin extends WorkerEntrypoint {
  async readState(credential, identityEvidence) {
    return callMonitorAdmin(this.env, credential, "read", undefined, identityEvidence);
  }
  async reconcile(credential, review, identityEvidence) {
    return callMonitorAdmin(this.env, credential, "reconcile", review, identityEvidence);
  }
}

export class AlarmState extends DurableObject {
  busy = false;

  async readMonitorState() {
    return readMonitorState(this.ctx.storage);
  }
  // 전송 중 pending 검토 또는 새 관측이 기존 상태를 덮어쓰지 않게 차단한다.
  async reconcileReviewedPending(review) {
    if (this.busy) return {status: "BLOCKED_BUSY"};
    this.busy = true;
    try {
      return await reconcilePending(this.ctx.storage, review);
    } finally {
      this.busy = false;
    }
  }

  async fetch(request) {
    if (request.method !== "POST" || new URL(request.url).pathname !== "/observe") {
      return new Response(null, {status: 404});
    }
    if (this.busy) return Response.json({status: "BLOCKED_BUSY"}, {status: 409});
    this.busy = true;
    try {
      const {observed, at} = await request.json();
      const result = await recordObservation(
        this.ctx.storage, observed, at, this.env.DISCORD_WEBHOOK_URL,
      );
      return Response.json(result, {status: result.status === "PASS" ? 200 : 409});
    } catch {
      return Response.json({status: "BLOCKED"}, {status: 503});
    } finally {
      this.busy = false;
    }
  }
}

export default {
  fetch() {
    return new Response(null, {status: 404});
  },
  scheduled(controller, env, ctx) {
    ctx.waitUntil((async () => {
      if (controller.cron !== CRON) throw Error("unknown_cron");
      validateWebhook(env.DISCORD_WEBHOOK_URL);
      const result = await probeTwice();
      const stub = env.ALERT_STATE.getByName("sp10-synthetic-pages");
      const reply = await stub.fetch("https://internal.invalid/observe", {
        method: "POST",
        body: JSON.stringify({observed: result.health, at: controller.scheduledTime}),
      });
      if (!reply.ok) throw Error("monitor_state_or_delivery_blocked");
    })());
  },
};
