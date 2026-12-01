// 삭제 대상의 실제 데이터는 영구적인 Worker/Pages 정적 파일로 빌드하지 않는다.
// 여기서는 합성 식별자만으로 컨트롤 플레인 게이트 연결 가능성을 재현한다.

export const API_CATALOG = "/api/catalog";
export const API_IMAGE = "/api/images/card.svg";
export const API_PATHS = new Set([API_CATALOG, API_IMAGE]);

const SYNTHETIC_ITEM = Object.freeze({
  id: "synthetic",
  title: "합성 카드",
  href: "https://example.com/project-1",
  image: API_IMAGE,
});

const IMAGE_MARKER = "SP04-GATE-SYNTHETIC-DELETE-CANDIDATE";

export function apiContentFor(version, path) {
  if (version !== "v1" && version !== "v2") return null;
  if (path === API_CATALOG) {
    return {
      status: 200,
      type: "application/json; charset=utf-8",
      body: JSON.stringify({version, items: version === "v1" ? [SYNTHETIC_ITEM] : []}),
    };
  }
  if (path === API_IMAGE) {
    if (version === "v2") {
      return {status: 404, type: "text/plain; charset=utf-8", body: "not found"};
    }
    return {
      status: 200,
      type: "image/svg+xml",
      body: `<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"><title>${IMAGE_MARKER}</title></svg>`,
    };
  }
  return null;
}
