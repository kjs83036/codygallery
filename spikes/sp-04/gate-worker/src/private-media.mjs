import {publicVersion, validState} from "./policy.mjs";

// 비공개 R2 바인딩 후보: 공개 객체 URL이 아닌 Worker 내부 get()만 사용한다.
// 실제 운영 버킷/학생 데이터는 연결하지 않는다.
export const MEDIA_CATALOG_PATH = "/api/media/catalog";
const MEDIA_IMAGE_PATH = /^\/api\/media\/images\/([A-Za-z0-9_-]{1,64})\.webp$/;
const DIGEST = /^[0-9a-f]{64}$/;
const MAX_CATALOG_BYTES = 32 * 1024;
const MAX_IMAGE_BYTES = 1024 * 1024;

const record = value => value !== null && typeof value === "object" && !Array.isArray(value);
const exactKeys = (value, keys) => record(value) && Object.keys(value).length === keys.length &&
  keys.every(key => Object.hasOwn(value, key));

export function isPrivateMediaPath(path) {
  return path === MEDIA_CATALOG_PATH || MEDIA_IMAGE_PATH.test(path);
}

function safeItem(item, generation) {
  if (!exactKeys(item, ["id", "title", "href", "image", "sha256", "published_generation"]) ||
      typeof item.id !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(item.id) ||
      typeof item.title !== "string" || !item.title.length || item.title.length > 160 ||
      /[\u0000-\u001f\u007f]/.test(item.title) ||
      typeof item.sha256 !== "string" || !DIGEST.test(item.sha256) ||
      item.published_generation !== generation ||
      item.image !== `/api/media/images/${item.id}.webp`) return false;
  // 이 후보는 합성 링크만 수용한다. 실제 제출 URL 검증은 SP-06/07의 별도 게이트다.
  try {
    const url = new URL(item.href);
    return url.origin === "https://example.com" && url.protocol === "https:" &&
      url.username === "" && url.password === "" &&
      !/[\u0000-\u0020\u007f\\]/.test(item.href) && item.href.length <= 2048;
  } catch {
    return false;
  }
}

function catalogFrom(raw, generation) {
  if (!exactKeys(raw, ["generation", "items"]) || raw.generation !== generation ||
      !Array.isArray(raw.items) || raw.items.length > 32) return null;
  const seen = new Set();
  for (const item of raw.items) {
    if (!safeItem(item, generation) || seen.has(item.id)) return null;
    seen.add(item.id);
  }
  return raw.items;
}

async function validLatest(readState, original) {
  const latest = await readState();
  return validState(latest) && publicVersion(latest) === "v2" &&
    latest.generation === original.generation &&
    latest.barrier === original.barrier && latest.mode === original.mode;
}

// null은 오류/오래된 자료를 뜻하며 호출자가 503(no-store)로 처리한다.
// 정상 카탈로그의 현재 세대는 차단 후 재발행 때 변경되어야 한다.
export async function privateMediaContent(path, media, state, readState) {
  if (!isPrivateMediaPath(path) || !media || typeof media.get !== "function" ||
      typeof readState !== "function" || !validState(state) ||
      publicVersion(state) !== "v2") return null;
  const catalog = await media.get("catalog/latest.json");
  if (!catalog || !Number.isSafeInteger(catalog.size) || catalog.size < 1 ||
      catalog.size > MAX_CATALOG_BYTES || typeof catalog.text !== "function") return null;
  const raw = await catalog.text();
  if (typeof raw !== "string" || new TextEncoder().encode(raw).byteLength > MAX_CATALOG_BYTES) {
    return null;
  }
  let data;
  try { data = JSON.parse(raw); } catch { return null; }
  const items = catalogFrom(data, state.generation);
  if (!items) return null;

  let content;
  if (path === MEDIA_CATALOG_PATH) {
    content = {
      status: 200, type: "application/json; charset=utf-8",
      body: JSON.stringify({generation: state.generation, items: items.map(({id, title, href, image}) =>
        ({id, title, href, image}))}),
    };
  } else {
    const id = MEDIA_IMAGE_PATH.exec(path)[1];
    const item = items.find(entry => entry.id === id);
    if (!item) {
      content = {status: 404, type: "text/plain; charset=utf-8", body: "not found"};
    } else {
      const image = await media.get(`images/${item.id}.webp`);
      if (!image || !Number.isSafeInteger(image.size) || image.size < 1 ||
          image.size > MAX_IMAGE_BYTES || image.httpMetadata?.contentType !== "image/webp" ||
          typeof image.arrayBuffer !== "function") return null;
      const body = await image.arrayBuffer();
      if (!(body instanceof ArrayBuffer) || body.byteLength !== image.size ||
          body.byteLength > MAX_IMAGE_BYTES) return null;
      const hash = await crypto.subtle.digest("SHA-256", body);
      const digest = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
      if (digest !== item.sha256) return null;
      content = {status: 200, type: "image/webp", body};
    }
  }
  // 자료를 읽는 도중 제거/차단이 들어온 경우 옛 응답을 방출하지 않는다.
  if (!await validLatest(readState, state)) return null;
  return content;
}
