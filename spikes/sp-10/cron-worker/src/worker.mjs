import {DurableObject} from "cloudflare:workers";
import {CRON, probeTwice, recordObservation, reconcilePending, validateWebhook} from "./monitor.mjs";

export class AlarmState extends DurableObject {
  // 외부 fetch 경로는 열지 않으며, 추후 별도 승인된 내부 바인딩에서만 호출한다.
  async reconcileReviewedPending(review) {
    return reconcilePending(this.ctx.storage, review);
  }

  async fetch(request) {
    if (request.method !== "POST" || new URL(request.url).pathname !== "/observe") {
      return new Response(null, {status: 404});
    }
    try {
      const {observed, at} = await request.json();
      const result = await recordObservation(
        this.ctx.storage, observed, at, this.env.DISCORD_WEBHOOK_URL,
      );
      return Response.json(result, {status: result.status === "PASS" ? 200 : 409});
    } catch {
      return Response.json({status: "BLOCKED"}, {status: 503});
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
