// SP-10 전용 합성 Pages URL만 점검하며 임의 외부 URL을 인수로 받지 않는다.
export const CRON = "17,47 * * * *";
export const CANONICAL_URL = "https://codygallery-sp10-20261130a.pages.dev/";
export const PINNED_SHA256 = "1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd";
export const MAX_BYTES = 32768;
export const PROBE_USER_AGENT = "CodyGallery-SP10-Health/1.0";

export function validateWebhook(url) {
  if (typeof url !== "string") throw Error("webhook_missing");
  let parsed;
  try { parsed = new URL(url); } catch { throw Error("webhook_invalid"); }
  if (parsed.protocol !== "https:" || parsed.hostname !== "discord.com" ||
      parsed.port || parsed.username || parsed.password || parsed.search || parsed.hash ||
      !/^\/api\/webhooks\/[0-9]{17,22}\/[A-Za-z0-9_-]{30,}$/.test(parsed.pathname)) {
    throw Error("webhook_invalid");
  }
  return parsed.href;
}

async function boundedBody(response) {
  if (Number(response.headers.get("content-length")) > MAX_BYTES) {
    throw Error("oversized_response");
  }
  if (!response.body) throw Error("missing_response_body");
  const reader = response.body.getReader();
  const chunks = [];
  let total = 0;
  try {
    for (;;) {
      const {value, done} = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_BYTES) throw Error("oversized_response");
      chunks.push(value);
    }
  } catch (error) {
    await reader.cancel().catch(() => {});
    throw error;
  }
  const body = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) { body.set(chunk, offset); offset += chunk.byteLength; }
  return body;
}

export async function probeOnce(fetcher = fetch, digest = crypto.subtle.digest.bind(crypto.subtle)) {
  try {
    const response = await fetcher(CANONICAL_URL, {
      method: "GET", redirect: "manual", cache: "no-store",
      signal: AbortSignal.timeout(10000),
      headers: {"Accept": "text/html", "Cache-Control": "no-store", "User-Agent": PROBE_USER_AGENT},
    });
    if (response.status !== 200) return {healthy: false, reason: "http_not_200"};
    const body = await boundedBody(response);
    const actual = Array.from(new Uint8Array(await digest("SHA-256", body)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    return {healthy: actual === PINNED_SHA256,
      reason: actual === PINNED_SHA256 ? "pinned_body" : "digest_mismatch"};
  } catch {
    return {healthy: false, reason: "probe_failed"};
  }
}

export async function probeTwice(
  fetcher = fetch, digest = crypto.subtle.digest.bind(crypto.subtle),
  sleep = ms => new Promise(resolve => setTimeout(resolve, ms)),
) {
  const first = await probeOnce(fetcher, digest);
  await sleep(2000);
  const second = await probeOnce(fetcher, digest);
  return {first, second, health: first.healthy === second.healthy ?
    (first.healthy ? "healthy" : "down") : "inconclusive"};
}

export async function deliverDiscord(url, state, post = fetch) {
  const webhook = validateWebhook(url);
  const message = state === "down"
    ? "[CodyGallery SP-10 합성 감시] 두 차례 HTTPS/고정 SHA 검증 실패. 실제 제품 장애로 확정하지 않음."
    : "[CodyGallery SP-10 합성 감시] 두 차례 HTTPS/고정 SHA 정상 복구. 실제 제품 상태가 아님.";
  let response;
  try {
    response = await post(webhook + "?wait=true", {
      method: "POST", redirect: "manual",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({content: message}),
    });
    if (response.status !== 200) return {acknowledged: false, reason: "delivery_unconfirmed"};
    const content = await response.json();
    if (!/^[0-9]{17,22}$/.test(content?.id ?? "")) {
      return {acknowledged: false, reason: "ack_id_invalid"};
    }
    return {acknowledged: true, reason: "acknowledged"};
  } catch {
    return {acknowledged: false, reason: "delivery_unconfirmed"};
  }
}

function validPersistedState(state) {
  return state !== null && typeof state === "object" &&
    ["unknown", "healthy", "down"].includes(state.health) &&
    Number.isSafeInteger(state.lastAt) && state.lastAt >= -1 &&
    (state.lastAlertAt === null ||
      (Number.isSafeInteger(state.lastAlertAt) && state.lastAlertAt >= 0 && state.lastAlertAt <= state.lastAt)) &&
    (state.reviewHistory === undefined ||
      (Array.isArray(state.reviewHistory) && state.reviewHistory.length <= 20 &&
        state.reviewHistory.every(item => item && typeof item === "object" &&
          Number.isSafeInteger(item.at) && item.at >= 0 &&
          Number.isSafeInteger(item.reviewedAt) && item.reviewedAt >= item.at &&
          ["confirmed_delivered", "handled_without_delivery"].includes(item.decision) &&
          typeof item.reviewer === "string" && typeof item.evidence === "string"))) &&
    (state.pending === null ||
      (state.pending !== null && typeof state.pending === "object" &&
        ["unknown", "healthy", "down"].includes(state.pending.from) &&
        ["healthy", "down"].includes(state.pending.to) &&
        state.pending.from === state.health && state.pending.to !== state.health &&
        Number.isSafeInteger(state.pending.at) && state.pending.at >= 0 &&
        state.pending.at === state.lastAt));
}

// 저장된 원장을 확인하고 선점한 뒤에만 POST한다. 전송 후 ACK 저장 실패는
// 자동 재시도가 아니라 수동 점검 대상으로 남겨 중복 전송을 막는다.
export async function recordObservation(storage, observed, at, url, post = fetch) {
  validateWebhook(url);
  if (!["healthy", "down", "inconclusive"].includes(observed) ||
      !Number.isSafeInteger(at) || at < 0) throw Error("observation_invalid");
  const state = await storage.get("monitor-state") ?? {
    health: "unknown", lastAt: -1, pending: null, lastAlertAt: null,
  };
  if (!validPersistedState(state)) throw Error("monitor_state_invalid");
  if (state.pending) return {status: "BLOCKED_PENDING_ACK", transition: "none"};
  if (at <= state.lastAt) return {status: "STALE", transition: "none"};
  state.lastAt = at;
  if (observed === "inconclusive") {
    await storage.put("monitor-state", state);
    return {status: "INCONCLUSIVE", transition: "none"};
  }
  if (observed === state.health || (state.health === "unknown" && observed === "healthy")) {
    state.health = observed;
    await storage.put("monitor-state", state);
    return {status: "PASS", transition: "none"};
  }
  const previous = state.health;
  state.pending = {from: previous, to: observed, at};
  await storage.put("monitor-state", state);
  const ack = await deliverDiscord(url, observed, post);
  if (!ack.acknowledged) return {status: "BLOCKED_PENDING_ACK", transition: "none"};
  state.health = observed;
  state.pending = null;
  state.lastAlertAt = at;
  await storage.put("monitor-state", state);
  return {status: "PASS", transition: observed === "down" ? "incident" : "recovered"};
}

// 관리자 확인이 끝난 특정 pending만 수동 정리한다. 이 함수는 외부 HTTP 경로에 연결하지 않는다.
// ACK가 불명확한 메시지를 자동 재발송하는 경로를 만들지 않는다.
export async function reconcilePending(storage, review) {
  if (!review || !Number.isSafeInteger(review.at) || review.at < 0 ||
      !Number.isSafeInteger(review.reviewedAt) || review.reviewedAt < review.at ||
      !["healthy", "down"].includes(review.to) ||
      !["confirmed_delivered", "handled_without_delivery"].includes(review.decision) ||
      typeof review.reviewer !== "string" || !/^[A-Za-z0-9_.-]{1,80}$/.test(review.reviewer) ||
      typeof review.evidence !== "string" || review.evidence.length > 200 ||
      (review.decision === "confirmed_delivered" &&
        !/^[0-9]{17,22}$/.test(review.evidence)) ||
      (review.decision === "handled_without_delivery" &&
        (review.manualIncidentHandled !== true || review.evidence.trim().length < 8))) {
    throw Error("review_invalid");
  }
  const state = await storage.get("monitor-state");
  if (!validPersistedState(state)) throw Error("monitor_state_invalid");
  if (state.pending === null) return {status: "BLOCKED_NO_PENDING"};
  if (state.pending.at !== review.at || state.pending.to !== review.to) {
    return {status: "BLOCKED_STALE_REVIEW"};
  }
  state.reviewHistory = [...(state.reviewHistory ?? []), {
    at: review.at, reviewedAt: review.reviewedAt, decision: review.decision,
    reviewer: review.reviewer, evidence: review.evidence,
  }].slice(-20);
  state.health = state.pending.to;
  state.pending = null;
  if (review.decision === "confirmed_delivered") state.lastAlertAt = review.at;
  await storage.put("monitor-state", state);
  return {status: "PASS", decision: review.decision};
}

// 읽기는 원장을 생성하거나 변경하지 않으며 검토자와 증거 원문을 반환하지 않는다.
export async function readMonitorState(storage) {
  const state = await storage.get("monitor-state");
  if (state === undefined) return {status: "NOT_INITIALIZED"};
  if (!validPersistedState(state)) throw Error("monitor_state_invalid");
  return {status: "PASS", health: state.health, lastAt: state.lastAt,
    lastAlertAt: state.lastAlertAt, pending: state.pending === null ? null : {
      from: state.pending.from, to: state.pending.to, at: state.pending.at,
    }, reviewCount: (state.reviewHistory ?? []).length};
}
