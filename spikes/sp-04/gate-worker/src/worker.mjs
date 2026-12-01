import {DurableObject} from "cloudflare:workers";
import {INITIAL_STATE, validState, transition} from "./policy.mjs";
import {json, unavailable, handlePublicFetch} from "./public-gate.mjs";

// 서비스 내부 바인딩에서만 호출한다. 외부 요청의 인증은 Worker의 제어 엔드포인트가 담당한다.
export class SafetyLedger extends DurableObject {
  async fetch(request) {
    try {
      const existing = await this.ctx.storage.get("state");
      const state = existing === undefined ? {...INITIAL_STATE} : existing;
      if (!validState(state)) return unavailable();
      if (request.method === "GET") return json(state);
      if (request.method !== "POST") return json({error: "method_not_allowed"}, 405);
      const raw = await request.text();
      if (raw.length > 512) return json({error: "request_too_large"}, 413);
      let change;
      try { change = JSON.parse(raw); } catch { return json({error: "invalid_json"}, 400); }
      const decision = transition(state, change);
      if (!decision.ok) return json({error: decision.reason}, 409);
      await this.ctx.storage.put("state", decision.next);
      return json(decision.next);
    } catch {
      return unavailable();
    }
  }
}

export default {
  fetch: handlePublicFetch,
};
