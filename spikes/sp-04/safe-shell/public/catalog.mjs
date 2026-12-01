// 정적 빌드에는 작품 데이터가 없다. 동적 API는 요청마다 안전 원장을 확인해야 한다.
const API_CATALOG = "/api/catalog";
const ALLOWED_LINK_ORIGIN = "https://example.com";
const SAFE_IMAGE_PATH = /^\/api\/images\/[a-zA-Z0-9_-]{1,80}\.(?:webp|png|jpe?g|svg)$/;
const MAX_ITEMS = 32;
const MAX_BODY_LENGTH = 64 * 1024;

function isRecord(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function hasExactKeys(value, keys) {
  return isRecord(value) && Object.keys(value).length === keys.length &&
    keys.every(key => Object.hasOwn(value, key));
}

function checkedHref(value) {
  if (typeof value !== "string" || value.length > 2048 ||
      /[\u0000-\u0020\u007f\\]/.test(value)) throw new Error("catalog_href_invalid");
  let parsed;
  try { parsed = new URL(value); } catch { throw new Error("catalog_href_invalid"); }
  if (parsed.origin !== ALLOWED_LINK_ORIGIN || parsed.protocol !== "https:" ||
      parsed.username || parsed.password) throw new Error("catalog_href_invalid");
  return parsed.href;
}

function checkedImage(value) {
  if (typeof value !== "string" || !SAFE_IMAGE_PATH.test(value)) {
    throw new Error("catalog_image_invalid");
  }
  return value;
}

export function validateCatalog(value) {
  if (!hasExactKeys(value, ["version", "items"]) ||
      (value.version !== "v1" && value.version !== "v2") ||
      !Array.isArray(value.items) || value.items.length > MAX_ITEMS ||
      (value.version === "v2" && value.items.length !== 0)) {
    throw new Error("catalog_schema_invalid");
  }
  const seen = new Set();
  const items = value.items.map(item => {
    if (!hasExactKeys(item, ["id", "title", "href", "image"]) ||
        typeof item.id !== "string" || !/^[a-zA-Z0-9_-]{1,64}$/.test(item.id) ||
        seen.has(item.id) || typeof item.title !== "string" ||
        item.title.length < 1 || item.title.length > 160 ||
        /[\u0000-\u001f\u007f]/.test(item.title)) {
      throw new Error("catalog_schema_invalid");
    }
    seen.add(item.id);
    return {id: item.id, title: item.title, href: checkedHref(item.href), image: checkedImage(item.image)};
  });
  return {version: value.version, items};
}

export async function fetchCatalog({fetchImpl = globalThis.fetch, timeoutMs = 5000, signal} = {}) {
  if (!Number.isSafeInteger(timeoutMs) || timeoutMs < 1) throw new Error("catalog_timeout_invalid");
  const controller = new AbortController();
  const cancel = () => controller.abort();
  if (signal?.aborted) cancel();
  signal?.addEventListener("abort", cancel, {once: true});
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => {
      controller.abort();
      reject(new Error("catalog_timeout"));
    }, timeoutMs);
  });
  const request = (async () => {
    const response = await fetchImpl(API_CATALOG, {
      method: "GET", cache: "no-store", credentials: "same-origin",
      redirect: "error", signal: controller.signal,
      headers: {Accept: "application/json"},
    });
    if (response.status !== 200 || response.redirected ||
        !/^application\/json(?:\s*;|$)/i.test(response.headers.get("Content-Type") || "") ||
        !/(?:^|,)\s*no-store(?:\s*,|\s*$)/i.test(response.headers.get("Cache-Control") || "")) {
      throw new Error("catalog_unavailable");
    }
    const raw = await response.text();
    if (raw.length > MAX_BODY_LENGTH) throw new Error("catalog_too_large");
    let data;
    try { data = JSON.parse(raw); } catch { throw new Error("catalog_json_invalid"); }
    return validateCatalog(data);
  })();
  try {
    return await Promise.race([request, timeout]);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
  }
}
