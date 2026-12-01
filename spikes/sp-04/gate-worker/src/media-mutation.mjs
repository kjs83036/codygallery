import {INITIAL_STATE, publicVersion, transition, validState} from "./policy.mjs";
import {MAX_CATALOG_BYTES, MAX_IMAGE_BYTES, catalogFrom, mediaCatalogKey, mediaImageKey, sha256Hex} from "./private-media.mjs";

export const MAX_MEDIA_BODY_BYTES = 1500000;
const IDENTIFIER = /^[A-Za-z0-9_-]{1,64}$/;
const BASE64 = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/;
const fail = (status, error) => ({status, error});
const ownKeys = (value, keys) => value !== null && typeof value === "object" &&
  !Array.isArray(value) && Object.keys(value).length === keys.length &&
  keys.every(key => Object.hasOwn(value, key));
const DIGEST = /^[0-9a-f]{64}$/;

// DO가 보증한 목록의 digest를 응답에 결합한다. 부재/손상/pending은 모든 조회에 503을 만든다.
export async function readPublicSafetyState(storage, media) {
  if (!storage || typeof storage.get !== "function") return null;
  try {
    const existing = await storage.get("state");
    const state = existing === undefined ? {...INITIAL_STATE} : existing;
    if (!validState(state) || await storage.get("media_pending") !== undefined ||
        await storage.get("media_emergency") !== undefined) return null;
    if (typeof media?.getWithMetadata !== "function" || publicVersion(state) !== "v2") return state;
    const manifest = await storage.get("media_catalog");
    const digest = await storage.get("media_catalog_sha256");
    if (!catalogFrom(manifest, state.generation) || typeof digest !== "string" ||
        !DIGEST.test(digest) || await sha256Hex(JSON.stringify(manifest)) !== digest) return null;
    return {...state, media_catalog_sha256: digest};
  } catch {
    return null;
  }
}

async function parseChange(input) {
  if (!input || !Number.isSafeInteger(input.expected_generation) || input.expected_generation < 0) {
    return null;
  }
  if (input.action === "delete" && ownKeys(input, ["expected_generation", "action", "id"]) &&
      typeof input.id === "string" && IDENTIFIER.test(input.id)) {
    return {action: "delete", expected_generation: input.expected_generation, id: input.id};
  }
  if (input.action !== "upsert" ||
      !ownKeys(input, ["expected_generation", "action", "item", "image_base64"]) ||
      !ownKeys(input.item, ["id", "title", "href"]) || !IDENTIFIER.test(input.item.id) ||
      typeof input.image_base64 !== "string" || input.image_base64.length > Math.ceil(MAX_IMAGE_BYTES * 4 / 3) + 4 ||
      !BASE64.test(input.image_base64)) return null;
  try {
    const raw = atob(input.image_base64);
    if (raw.length < 12 || raw.length > MAX_IMAGE_BYTES ||
        raw.slice(0, 4) !== "RIFF" || raw.slice(8, 12) !== "WEBP") return null;
    const bytes = Uint8Array.from(raw, char => char.charCodeAt(0));
    const hash = await crypto.subtle.digest("SHA-256", bytes);
    const sha256 = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
    return {action: "upsert", expected_generation: input.expected_generation,
      bytes, item: {...input.item, sha256}};
  } catch {
    return null;
  }
}

// DO 트랜잭션 안에서 안전 세대·예약을 먼저 저장해 KV 쓰기 실패 시에도 공개가 차단된다.
export async function applyKvMediaMutation(storage, media, input) {
  if (!storage || typeof storage.transaction !== "function") return fail(503, "media_storage_unavailable");
  const change = await parseChange(input);
  if (!change) return fail(400, "invalid_media_change");

  let begin;
  try {
    begin = await storage.transaction(async tx => {
      const current = await tx.get("state");
      if (!validState(current)) return fail(503, "invalid_safety_state");
      const ongoing = await tx.get("media_pending");
      if (ongoing !== undefined) {
        // 긴급 삭제를 409로 버리면 대기 중인 writer가 다시 게시할 수 있다.
        // 실제 객체 삭제 확정이 아니라 전체 공개를 추가 차단하는 선점이다.
        if (change.action !== "delete" || current.mode !== "blocked" ||
            !ownKeys(ongoing, ["blocked_generation", "publish_generation"]) ||
            ongoing.blocked_generation !== current.generation ||
            change.expected_generation !== current.generation - 1) {
          return fail(409, "media_pending");
        }
        const emergency = transition(current, {
          expected_generation: current.generation, next_generation: current.generation + 1, mode: "blocked",
        });
        if (!emergency.ok) return fail(409, emergency.reason);
        await tx.put("state", emergency.next);
        await tx.put("media_emergency", {id: change.id, generation: emergency.next.generation});
        return {status: 202, action: "emergency_blocked", id: change.id,
          generation: emergency.next.generation};
      }
      if (!media || typeof media.getWithMetadata !== "function" ||
          typeof media.put !== "function" || typeof media.delete !== "function") {
        return fail(503, "media_storage_unavailable");
      }
      if (current.generation !== change.expected_generation) return fail(409, "stale_generation");
      if (publicVersion(current) !== "v2") return fail(409, "safety_gate_closed");

      const previous = await tx.get("media_catalog");
      if (previous === undefined) return fail(503, "missing_media_catalog");
      const oldItems = catalogFrom(previous, current.generation);
      if (!oldItems) return fail(503, "invalid_previous_catalog");
      const previousHash = await tx.get("media_catalog_sha256");
      if (typeof previousHash !== "string" || !DIGEST.test(previousHash) ||
          await sha256Hex(JSON.stringify(previous)) !== previousHash) {
        return fail(503, "invalid_previous_catalog_hash");
      }
      const oldItem = oldItems.find(item => item.id === (change.id ?? change.item.id));
      if (change.action === "delete" && !oldItem) return fail(404, "media_not_found");

      const blocked = transition(current, {
        expected_generation: current.generation, next_generation: current.generation + 1, mode: "blocked",
      });
      if (!blocked.ok) return fail(409, blocked.reason);
      const publish = transition(blocked.next, {
        expected_generation: blocked.next.generation,
        next_generation: blocked.next.generation + 1, mode: "v2",
      });
      if (!publish.ok) return fail(409, publish.reason);
      const items = oldItems.filter(item => item.id !== (change.id ?? change.item.id))
        .map(item => ({...item, published_generation: publish.next.generation}));
      if (change.action === "upsert") {
        items.push({...change.item, image: `/api/media/images/${change.item.id}.webp`,
          published_generation: publish.next.generation, storage_generation: publish.next.generation});
      }
      const catalog = {generation: publish.next.generation, items};
      const body = JSON.stringify(catalog);
      if (!catalogFrom(catalog, publish.next.generation) ||
          new TextEncoder().encode(body).byteLength > MAX_CATALOG_BYTES) {
        return fail(400, "invalid_catalog");
      }
      // 오래된 이미지 키는 다른 카드가 같은 SHA를 참조하면 보존한다.
      const staleImage = oldItem && !items.some(item =>
        mediaImageKey(media, item) === mediaImageKey(media, oldItem))
        ? mediaImageKey(media, oldItem) : null;
      const pending = {blocked_generation: blocked.next.generation,
        publish_generation: publish.next.generation};
      await tx.put("state", blocked.next);
      await tx.put("media_pending", pending);
      return {status: 202, blocked: blocked.next, published: publish.next,
        pending, catalog, body, staleImage,
        imageKey: change.action === "upsert"
          ? mediaImageKey(media, items.find(item => item.id === change.item.id)) : null};
    });
  } catch {
    return fail(503, "safety_reservation_failed");
  }
  if (begin.action === "emergency_blocked" || begin.status !== 202) return begin;

  try {
    if (change.action === "upsert") {
      await media.put(begin.imageKey, change.bytes, {
        metadata: {contentType: "image/webp"},
      });
    }
    await media.put(mediaCatalogKey(media, begin.published.generation),
      new TextEncoder().encode(begin.body), {metadata: {contentType: "application/json"}});
    if (begin.staleImage) await media.delete(begin.staleImage);
  } catch {
    // KV 실패 후 자동 복귀 금지: DO는 blocked·pending 상태를 유지한다.
    return fail(503, "media_write_failed");
  }

  try {
    return await storage.transaction(async tx => {
      const current = await tx.get("state");
      const pending = await tx.get("media_pending");
      if (!validState(current) || current.mode !== "blocked" ||
          current.generation !== begin.blocked.generation ||
          current.barrier !== begin.blocked.barrier ||
          !ownKeys(pending, ["blocked_generation", "publish_generation"]) ||
          pending.blocked_generation !== begin.pending.blocked_generation ||
          pending.publish_generation !== begin.pending.publish_generation) {
        return fail(409, "safety_state_changed");
      }
      await tx.put("media_catalog", begin.catalog);
      await tx.put("media_catalog_sha256", await sha256Hex(begin.body));
      await tx.put("state", begin.published);
      await tx.delete("media_pending");
      return {status: 200, generation: begin.published.generation, action: change.action};
    });
  } catch {
    return fail(503, "media_publication_failed");
  }
}

// 기존 /__control 경로도 진행 중인 미디어 쓰기를 공개로 되돌릴 수 없도록 한다.
export async function applySafetyChange(storage, change) {
  if (!storage || typeof storage.transaction !== "function") return fail(503, "safety_unavailable");
  try {
    return await storage.transaction(async tx => {
      const existing = await tx.get("state");
      const current = existing === undefined ? {generation: 0, barrier: 0, mode: "blocked"} : existing;
      if (!validState(current)) return fail(503, "invalid_safety_state");
      const pending = await tx.get("media_pending");
      if (pending !== undefined) {
        if (change?.mode !== "blocked" || current.mode !== "blocked") {
          return fail(409, "media_pending");
        }
        const emergency = transition(current, change);
        if (!emergency.ok) return fail(409, emergency.reason);
        await tx.put("state", emergency.next);
        await tx.put("media_emergency", {id: null, generation: emergency.next.generation});
        return {status: 200, ...emergency.next};
      }
      const decision = transition(current, change);
      if (!decision.ok) return fail(409, decision.reason);
      await tx.put("state", decision.next);
      return {status: 200, ...decision.next};
    });
  } catch {
    return fail(503, "safety_unavailable");
  }
}
