import test from "node:test";
import assert from "node:assert/strict";
import {INITIAL_STATE, transition, publicVersion, validState} from "../src/policy.mjs";

function advance(state, mode) {
  const result = transition(state, {
    expected_generation: state.generation, next_generation: state.generation + 1, mode,
  });
  assert.equal(result.ok, true);
  return result.next;
}

test("최초 안전상태는 무조건 비공개", () => {
  assert.equal(publicVersion(INITIAL_STATE), null);
});

test("실제 삭제 순서에서는 옛 콘텐츠 재노출 금지", () => {
  const v1 = advance(INITIAL_STATE, "v1");
  assert.equal(publicVersion(v1), "v1");
  const blocked = advance(v1, "blocked");
  assert.equal(blocked.barrier, 2);
  assert.equal(publicVersion(blocked), null);
  const v2 = advance(blocked, "v2");
  assert.equal(publicVersion(v2), "v2");
  assert.deepEqual(transition(v2, {expected_generation: 3, next_generation: 4, mode: "v1"}),
    {ok: false, reason: "unsafe_old_version_rejected"});
});

test("경합·중복·미래 세대 점프 거부", () => {
  const v1 = advance(INITIAL_STATE, "v1");
  for (const expected_generation of [0, 2, -1]) {
    assert.equal(transition(v1, {expected_generation, next_generation: 2, mode: "blocked"}).ok, false);
  }
  assert.equal(transition(v1, {expected_generation: 1, next_generation: 100, mode: "blocked"}).ok, false);
});

test("차단 전 안전 후보 재개와 변조 상태는 거부", () => {
  assert.equal(transition(INITIAL_STATE, {expected_generation: 0, next_generation: 1, mode: "v2"}).ok, false);
  assert.equal(publicVersion({generation: 1, barrier: 2, mode: "v2"}), null);
  assert.equal(publicVersion({generation: 3, barrier: 2, mode: "v1"}), null);
  assert.equal(publicVersion({generation: 5, barrier: 0, mode: "v1"}), null);
  assert.equal(validState({generation: true, barrier: 0, mode: "v1"}), false);
});

test("2차 차단과 재개 뒤에도 단조 barrier 유지", () => {
  const v2 = advance(advance(advance(INITIAL_STATE, "v1"), "blocked"), "v2");
  const blocked = advance(v2, "blocked");
  assert.equal(blocked.barrier, 4);
  const recovery = advance(blocked, "v2");
  assert.equal(publicVersion(recovery), "v2");
  assert.equal(transition(recovery, {expected_generation: 5, next_generation: 6, mode: "v1"}).ok, false);
});
