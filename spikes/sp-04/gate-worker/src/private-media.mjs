import {publicVersion, validState} from "./policy.mjs";

// 비공개 R2 또는 Workers KV 바인딩: 공개 객체 URL 없이 Worker 내부에서만 읽는다.
// 실제 운영 버킷/학생 데이터는 연결하지 않는다.
export const MEDIA_CATALOG_PATH = "/api/media/catalog";
const MEDIA_IMAGE_PATH = /^\/api\/media\/images\/([A-Za-z0-9_-]{1,64})\.webp$/;
const DIGEST = /^[0-9a-f]{64}$/;
export const MAX_CATALOG_BYTES = 32 * 1024;
export const MAX_IMAGE_BYTES = 1024 * 1024;

const record = value => value !== null && typeof value === "object" && !Array.isArray(value);
const exactKeys = (value, keys) => record(value) && Object.keys(value).length === keys.length &&
  keys.every(key => Object.hasOwn(value, key));

export async function sha256Hex(value) {
  const bytes = typeof value === "string" ? new TextEncoder().encode(value) : value;
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
}

// KV는 바이너리 값을 R2 객체 대신 반환한다. 메타데이터·크기를 확인한 뒤 동일한 읽기 계약으로 변환한다.
// KV의 같은 키는 오래된 값을 반환할 수 있으므로 삭제·교체 시 DO 세대 증가가 반드시 선행되어야 한다.
// 그 이후에는 아래 카탈로그 세대·DO 재조회로 이전 세대 자료를 거부한다.
async function readPrivateObject(media, key, maxBytes) {
  if (typeof media.getWithMetadata !== "function") return media.get(key);
  const result = await media.getWithMetadata(key, {type: "arrayBuffer"});
  if (!record(result) || !(result.value instanceof ArrayBuffer) ||
      result.value.byteLength < 1 || result.value.byteLength > maxBytes) return null;
  const bytes = result.value;
  const metadata = record(result.metadata) ? result.metadata : null;
  return {
    size: bytes.byteLength,
    httpMetadata: {contentType: metadata?.contentType},
    text: async () => new TextDecoder("utf-8", {fatal: true}).decode(bytes),
    arrayBuffer: async () => bytes,
  };
}

export function isPrivateMediaPath(path) {
  return path === MEDIA_CATALOG_PATH || MEDIA_IMAGE_PATH.test(path);
}

// KV에서는 세대별 카탈로그·내용 해시별 이미지만 조회한다. 기존 R2 읽기 계약은 보존한다.
export function mediaCatalogKey(media, generation) {
  return typeof media?.getWithMetadata === "function"
    ? `catalog/g-${generation}.json` : "catalog/latest.json";
}

export function mediaImageKey(media, item) {
  return typeof media?.getWithMetadata === "function"
    ? item.storage_generation === undefined
      ? `images/${item.sha256}.webp`
      : `images/g-${item.storage_generation}/${item.sha256}.webp`
    : `images/${item.id}.webp`;
}

function safeItem(item, generation) {
  const keys = ["id", "title", "href", "image", "sha256", "published_generation"];
  if (Object.hasOwn(item ?? {}, "storage_generation")) keys.push("storage_generation");
  if (!exactKeys(item, keys) ||
      typeof item.id !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(item.id) ||
      typeof item.title !== "string" || !item.title.length || item.title.length > 160 ||
      /[\u0000-\u001f\u007f]/.test(item.title) ||
      typeof item.sha256 !== "string" || !DIGEST.test(item.sha256) ||
      (item.storage_generation !== undefined &&
       (!Number.isSafeInteger(item.storage_generation) || item.storage_generation < 1 ||
        item.storage_generation > generation)) ||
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

export function catalogFrom(raw, generation) {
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
    latest.barrier === original.barrier && latest.mode === original.mode &&
    latest.media_catalog_sha256 === original.media_catalog_sha256;
}

// null은 오류/오래된 자료를 뜻하며 호출자가 503(no-store)로 처리한다.
// 정상 카탈로그의 현재 세대는 차단 후 재발행 때 변경되어야 한다.
export async function privateMediaContent(path, media, state, readState) {
  if (!isPrivateMediaPath(path) || !media || typeof media.get !== "function" ||
      typeof readState !== "function" || !validState(state) ||
      publicVersion(state) !== "v2") return null;
  const catalog = await readPrivateObject(media, mediaCatalogKey(media, state.generation), MAX_CATALOG_BYTES);
  if (!catalog || !Number.isSafeInteger(catalog.size) || catalog.size < 1 ||
      catalog.size > MAX_CATALOG_BYTES || typeof catalog.text !== "function") return null;
  const raw = await catalog.text();
  if (typeof raw !== "string" || new TextEncoder().encode(raw).byteLength > MAX_CATALOG_BYTES) {
    return null;
  }
  let data;
  try { data = JSON.parse(raw); } catch { return null; }
  const isKv = typeof media.getWithMetadata === "function";
  if (isKv && (!DIGEST.test(state.media_catalog_sha256 ?? "") ||
      await sha256Hex(raw) !== state.media_catalog_sha256)) return null;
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
      const image = await readPrivateObject(media, mediaImageKey(media, item), MAX_IMAGE_BYTES);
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
