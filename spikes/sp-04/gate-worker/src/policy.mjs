// Cloudflare 제어 상태의 합성 불변식. 실제 운영 키·백업 신뢰 원장을 대체하지 않는다.
const MODES = new Set(["v1", "blocked", "v2"]);

export const INITIAL_STATE = Object.freeze({generation: 0, barrier: 0, mode: "blocked"});

export function validState(s) {
  return s !== null && typeof s === "object" && !Array.isArray(s) &&
    Number.isSafeInteger(s.generation) && s.generation >= 0 &&
    Number.isSafeInteger(s.barrier) && s.barrier >= 0 &&
    s.barrier <= s.generation && MODES.has(s.mode) &&
    (s.mode !== "v1" || (s.generation === 1 && s.barrier === 0)) &&
    (s.mode !== "v2" || s.barrier >= 2);
}

export function transition(current, change) {
  if (!validState(current) || !change || typeof change !== "object" ||
      !Number.isSafeInteger(change.expected_generation) ||
      !Number.isSafeInteger(change.next_generation) ||
      change.expected_generation !== current.generation ||
      change.next_generation !== current.generation + 1) {
    return {ok: false, reason: "stale_or_invalid_generation"};
  }
  if (!MODES.has(change.mode)) return {ok: false, reason: "invalid_mode"};
  // V1은 초기 한 번만 공개 가능. 삭제 이후 과거 콘텐츠로 후퇴 불가.
  if (change.mode === "v1" && current.generation !== 0) {
    return {ok: false, reason: "unsafe_old_version_rejected"};
  }
  if (change.mode === "v2" && current.barrier < 2) {
    return {ok: false, reason: "safety_barrier_required"};
  }
  const barrier = change.mode === "blocked"
    ? Math.max(current.barrier, change.next_generation)
    : current.barrier;
  const next = {generation: change.next_generation, barrier, mode: change.mode};
  return validState(next) ? {ok: true, next} : {ok: false, reason: "invalid_state"};
}

export function publicVersion(state) {
  if (!validState(state) || state.generation === 0) return null;
  if (state.mode === "v1" && state.barrier === 0) return "v1";
  if (state.mode === "v2" && state.barrier >= 2) return "v2";
  return null;
}
