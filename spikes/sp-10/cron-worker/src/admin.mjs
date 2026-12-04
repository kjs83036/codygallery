// 별도 관리 Secret이 없거나 틀리면 DO 바인딩에도 접근하지 않는다.
async function authorizeAdmin(expected, supplied) {
  const valid = value => typeof value === "string" && /^[A-Za-z0-9_-]{43,128}$/.test(value);
  if (!valid(expected) || !valid(supplied)) throw Error("admin_unauthorized");
  const encoder = new TextEncoder();
  const [a, b] = await Promise.all([expected, supplied].map(value =>
    crypto.subtle.digest("SHA-256", encoder.encode(value))));
  const left = new Uint8Array(a), right = new Uint8Array(b);
  let diff = 0;
  for (let i = 0; i < left.length; i++) diff |= left[i] ^ right[i];
  if (diff !== 0) throw Error("admin_unauthorized");
}

export async function callMonitorAdmin(env, credential, operation, review) {
  await authorizeAdmin(env.SP10_MONITOR_ADMIN_SECRET, credential);
  if (operation !== "read" && operation !== "reconcile") throw Error("admin_operation_invalid");
  const stub = env.ALERT_STATE.getByName("sp10-synthetic-pages");
  if (operation === "read") return stub.readMonitorState();
  return stub.reconcileReviewedPending(review);
}
