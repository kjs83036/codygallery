import {DurableObject} from "cloudflare:workers";
import {INITIAL_STATE, validState} from "./policy.mjs";
import {json, unavailable, handlePublicFetch} from "./public-gate.mjs";
import {applyKvMediaMutation, applySafetyChange, MAX_MEDIA_BODY_BYTES, readPublicSafetyState} from "./media-mutation.mjs";

// 서비스 내부 바인딩에서만 호출한다. 외부 요청의 인증은 Worker의 제어 엔드포인트가 담당한다.
export class SafetyLedger extends DurableObject {
  async fetch(request) {
    try {
      const existing = await this.ctx.storage.get("state");
      const state = existing === undefined ? {...INITIAL_STATE} : existing;
      if (!validState(state)) return unavailable();
      if (request.method === "GET") {
        const safe = await readPublicSafetyState(this.ctx.storage, this.env?.PRIVATE_MEDIA);
        return safe ? json(safe) : unavailable();
      }
      if (request.method !== "POST") return json({error: "method_not_allowed"}, 405);
      const raw = await request.text();
      const isMedia = new URL(request.url).pathname === "/media";
      if (raw.length > (isMedia ? MAX_MEDIA_BODY_BYTES : 512)) {
        return json({error: "request_too_large"}, 413);
      }
      let change;
      try { change = JSON.parse(raw); } catch { return json({error: "invalid_json"}, 400); }
      const result = isMedia
        ? await applyKvMediaMutation(this.ctx.storage, this.env?.PRIVATE_MEDIA, change)
        : await applySafetyChange(this.ctx.storage, change);
      const {status, ...body} = result;
      return json(body, status);
    } catch {
      return unavailable();
    }
  }
}

export default {
  fetch: handlePublicFetch,
};
