// SP-11 정적 스냅샷 탐색. 인기순 입력은 서버가 공개한 ID 순서뿐이며 클릭 횟수는 없다.
(function (host) {
  "use strict";

  function searchPage(snapshot, { sort = "popular", query = "", offset = 0 } = {}) {
    if (sort !== "popular" && sort !== "latest") throw new Error("invalid sort");
    if (!Number.isSafeInteger(offset) || offset < 0) throw new Error("invalid offset");
    const works = snapshot.works || [];
    const order = sort === "popular" ? snapshot.popular_ids : snapshot.latest_ids;
    if (!Array.isArray(order) || !Array.isArray(works)) throw new Error("invalid catalog");
    const lookup = new Map(works.map((work) => [work.id, work]));
    const needle = String(query).toLocaleLowerCase("ko");
    const matches = order.map((id) => lookup.get(id)).filter((work) => work && (
      String(work.name).toLocaleLowerCase("ko").includes(needle)
      || String(work.description || "").toLocaleLowerCase("ko").includes(needle)
    ));
    const items = matches.slice(offset, offset + 12);
    return { items, nextOffset: offset + 12 < matches.length ? offset + 12 : null };
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { searchPage };
  else host.CodyGalleryCatalogSearch = { searchPage };
})(typeof window === "undefined" ? globalThis : window);
