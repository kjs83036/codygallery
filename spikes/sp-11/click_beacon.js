// SP-11 비차단 이벤트 전송 후보: 외부 링크 기본 동작을 수정하지 않는다.
// 실제 Pages ↔ 관리 origin 쿠키/CORS/CSRF는 미확정(TBD-03)이며 같은 origin 검증용.
(function (host) {
  "use strict";

  function attachClickCapture(root, options = {}) {
    const endpoint = options.endpoint || "/events/click/";
    const navigatorApi = options.navigatorApi || host.navigator;
    const fetchApi = options.fetchApi || host.fetch;
    // Django HttpOnly CSRF 쿠키와 쌍을 이루는 렌더링된 토큰을 신뢰된 호출자가 전달.
    // 미제공 시 이벤트 전송을 건너뛰고 기본 외부 링크 이동만 유지한다.
    const csrfToken = options.csrfToken;
    const result = { attempted: 0, queued: 0 };

    function trySend(event) {
      // 브라우저 실제 사용자 click / Enter 활성화 / middle auxclick만 후보.
      if (event.isTrusted !== true) return;
      if (event.type === "auxclick" && event.button !== 1) return;
      const link = event.target?.closest?.("a[data-work-link][data-work-id][data-url-revision]");
      if (!link) return;
      const workId = link.dataset.workId;
      const revision = link.dataset.urlRevision;
      if (!/^[1-9]\d*$/.test(workId || "") || !/^[1-9]\d*$/.test(revision || "")) return;
      if (typeof csrfToken !== "string" || !/^[A-Za-z0-9]{32,64}$/.test(csrfToken)) return;
      const payload = new URLSearchParams({
        work_id: workId, revision, intent: "activation", csrfmiddlewaretoken: csrfToken,
      });
      result.attempted += 1;
      try {
        if (typeof navigatorApi?.sendBeacon === "function" && navigatorApi.sendBeacon(endpoint, payload)) {
          // queue 성공은 HTTP 수신/DB 기록 성공을 의미하지 않는다.
          result.queued += 1;
          return;
        }
        if (typeof fetchApi === "function") {
          const pending = fetchApi(endpoint, {
            method: "POST", body: payload, keepalive: true, credentials: "same-origin",
          });
          if (pending && typeof pending.catch === "function") pending.catch(() => {});
        }
      } catch (_error) {
        // 수집 실패는 링크 클릭을 방해하면 안 된다.
      }
    }

    root.addEventListener("click", trySend, { capture: true, passive: true });
    root.addEventListener("auxclick", trySend, { capture: true, passive: true });
    return result;
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { attachClickCapture };
  else host.CodyGalleryClickCapture = { attachClickCapture };
})(typeof window === "undefined" ? globalThis : window);
