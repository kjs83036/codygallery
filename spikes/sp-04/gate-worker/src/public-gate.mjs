import {publicVersion} from "./policy.mjs";
import {API_PATHS, apiContentFor} from "./api-content.mjs";
import {isPrivateMediaPath, privateMediaContent} from "./private-media.mjs";

const PATHS = new Set(["/", "/gallery/", "/catalog.json", "/images/card.svg", "/sitemap.xml"]);
const MARKER = "SP04-GATE-SYNTHETIC-DELETE-CANDIDATE";
const HEADERS = {
  "Cache-Control": "no-store, max-age=0",
  "X-Robots-Tag": "noindex, nofollow",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Content-Security-Policy": "default-src 'none'; sandbox",
};

export function json(body, status = 200) {
  return new Response(JSON.stringify(body), {status, headers: {...HEADERS, "Content-Type": "application/json; charset=utf-8"}});
}

export function unavailable() {
  return new Response("maintenance", {status: 503, headers: {...HEADERS, "Content-Type": "text/plain; charset=utf-8"}});
}

function contentFor(version, path) {
  const isOld = version === "v1";
  const marker = isOld ? MARKER : "SP04-GATE-SAFE-V2";
  if (path === "/" || path === "/gallery/") {
    return {body: `<!doctype html><html lang="ko"><head><meta charset="utf-8"></head><body>${marker}</body></html>`, type: "text/html; charset=utf-8"};
  }
  if (path === "/catalog.json") {
    return {body: JSON.stringify({version, items: isOld ? [{id: "synthetic", label: marker}] : []}), type: "application/json; charset=utf-8"};
  }
  if (path === "/images/card.svg") {
    return {body: `<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"><title>${marker}</title></svg>`, type: "image/svg+xml"};
  }
  return {body: `<?xml version="1.0"?><urlset><generation>${marker}</generation></urlset>`, type: "application/xml; charset=utf-8"};
}

async function safetyStub(env) {
  if (!env || !env.SAFETY || typeof env.SAFETY.getByName !== "function") return null;
  return env.SAFETY.getByName("sp04-gate-only");
}

// Durable Object 외부 요청 경계. 실패/잘못된 상태는 항상 유지보수 응답으로 닫는다.
export async function handlePublicFetch(request, env) {
  let url;
  try { url = new URL(request.url); } catch { return unavailable(); }
  if (url.pathname === "/__control") {
    if (request.method !== "POST") return json({error: "method_not_allowed"}, 405);
    if (typeof env?.CONTROL_TOKEN !== "string" || env.CONTROL_TOKEN.length < 48 ||
        request.headers.get("Authorization") !== `Bearer ${env.CONTROL_TOKEN}`) {
      return json({error: "forbidden"}, 403);
    }
    try {
      const stub = await safetyStub(env);
      if (!stub) return unavailable();
      return await stub.fetch(new Request("https://safety.invalid/update", {
        method: "POST", body: request.body, duplex: "half",
      }));
    } catch { return unavailable(); }
  }
  if (url.pathname === "/__media") {
    if (request.method !== "POST") return json({error: "method_not_allowed"}, 405);
    if (typeof env?.CONTROL_TOKEN !== "string" || env.CONTROL_TOKEN.length < 48 ||
        request.headers.get("Authorization") !== `Bearer ${env.CONTROL_TOKEN}`) {
      return json({error: "forbidden"}, 403);
    }
    try {
      const stub = await safetyStub(env);
      if (!stub) return unavailable();
      return await stub.fetch(new Request("https://safety.invalid/media", {
        method: "POST", body: request.body, duplex: "half",
      }));
    } catch { return unavailable(); }
  }
  if (request.method !== "GET" || (!PATHS.has(url.pathname) && !API_PATHS.has(url.pathname) &&
                                   !isPrivateMediaPath(url.pathname))) {
    return new Response("not found", {status: 404, headers: HEADERS});
  }
  try {
    const stub = await safetyStub(env);
    if (!stub) return unavailable();
    const response = await stub.fetch("https://safety.invalid/state");
    if (response.status !== 200) return unavailable();
    const state = await response.json();
    const version = publicVersion(state);
    if (!version) return unavailable();
    if (isPrivateMediaPath(url.pathname)) {
      const content = await privateMediaContent(url.pathname, env?.PRIVATE_MEDIA, state, async () => {
        const latest = await stub.fetch("https://safety.invalid/state");
        return latest.status === 200 ? await latest.json() : null;
      });
      if (!content) return unavailable();
      return new Response(content.body, {
        status: content.status,
        headers: {...HEADERS, "Content-Type": content.type,
                  "X-Synthetic-Safety-Generation": String(state.generation)},
      });
    }
    if (API_PATHS.has(url.pathname)) {
      const content = apiContentFor(version, url.pathname);
      if (!content) return unavailable();
      return new Response(content.body, {
        status: content.status,
        headers: {...HEADERS, "Content-Type": content.type,
                  "X-Synthetic-Safety-Generation": String(state.generation)},
      });
    }
    const body = contentFor(version, url.pathname);
    return new Response(body.body, {
      status: 200,
      headers: {...HEADERS, "Content-Type": body.type, "X-Synthetic-Safety-Generation": String(state.generation)},
    });
  } catch {
    return unavailable();
  }
}
