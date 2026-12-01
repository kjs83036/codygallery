import {fetchCatalog, fetchPrivateCatalog} from "./catalog.mjs";

const activeShells = new WeakMap();

function setUnavailable(root, status) {
  root.replaceChildren();
  root.hidden = true;
  status.hidden = false;
  status.textContent = "현재 작품 목록을 안전하게 표시할 수 없습니다.";
}

export function renderCatalog(root, status, catalog, doc = document) {
  // 검증은 append 이전에 끝나야 한다. 텍스트/속성은 DOM API로만 설정한다.
  const fragment = doc.createDocumentFragment();
  for (const item of catalog.items) {
    const card = doc.createElement("li");
    card.className = "card";
    const link = doc.createElement("a");
    link.className = "card-link";
    link.href = item.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";

    const image = doc.createElement("img");
    image.className = "card-image";
    image.src = item.image;
    image.alt = "";
    image.loading = "lazy";
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";

    const title = doc.createElement("h2");
    title.className = "card-title";
    title.textContent = item.title;
    link.append(image, title);
    card.append(link);
    fragment.append(card);
  }
  root.replaceChildren(fragment);
  root.hidden = catalog.items.length === 0;
  status.hidden = catalog.items.length !== 0;
  status.textContent = catalog.items.length === 0 ? "현재 공개된 작품이 없습니다." : "";
}

export function createApp({root, status, doc, fetchImpl, loadCatalog = fetchCatalog} = {}) {
  if (!root || !status || !doc || typeof fetchImpl !== "function" ||
      typeof loadCatalog !== "function") {
    throw new Error("catalog_ui_missing");
  }
  let sequence = 0;
  let activeController;
  let stopped = false;
  return {
    async refresh() {
      if (stopped) return;
      sequence += 1;
      const current = sequence;
      activeController?.abort();
      const controller = new AbortController();
      activeController = controller;
      // 진행 중이거나 실패한 요청 뒤에는 이전 링크/이미지를 남기지 않는다.
      root.replaceChildren();
      root.hidden = true;
      status.hidden = false;
      status.textContent = "목록을 확인하는 중입니다.";
      try {
        const catalog = await loadCatalog({fetchImpl, signal: controller.signal});
        if (current !== sequence) return;
        renderCatalog(root, status, catalog, doc);
      } catch {
        if (current === sequence) setUnavailable(root, status);
      } finally {
        if (current === sequence) activeController = undefined;
      }
    },
    stop() {
      if (stopped) return;
      stopped = true;
      sequence += 1;
      activeController?.abort();
      activeController = undefined;
      setUnavailable(root, status);
    },
  };
}

export function startShell({win = globalThis.window, doc = globalThis.document,
  fetchImpl = globalThis.fetch, intervalMs = 15_000} = {}) {
  if (!win || !doc || !Number.isSafeInteger(intervalMs) || intervalMs < 1) {
    throw new Error("catalog_shell_invalid");
  }
  if (activeShells.has(doc)) return activeShells.get(doc);
  const root = doc.getElementById("gallery");
  const status = doc.getElementById("catalog-status");
  // /?private-media=1은 비공개 R2 매개 경로의 실험 UI만 활성화한다.
  const loadCatalog = win.location?.search === "?private-media=1" ? fetchPrivateCatalog : fetchCatalog;
  const app = createApp({root, status, doc, fetchImpl, loadCatalog});
  const revalidate = () => { if (!doc.hidden) app.refresh(); };
  const timer = win.setInterval(revalidate, intervalMs);
  doc.addEventListener("visibilitychange", revalidate);
  win.addEventListener("focus", revalidate);
  win.addEventListener("pageshow", revalidate);
  let stopped = false;
  const shell = {
    stop() {
      if (stopped) return;
      stopped = true;
      win.clearInterval(timer);
      doc.removeEventListener("visibilitychange", revalidate);
      win.removeEventListener("focus", revalidate);
      win.removeEventListener("pageshow", revalidate);
      app.stop();
      activeShells.delete(doc);
    },
  };
  activeShells.set(doc, shell);
  app.refresh();
  return shell;
}

if (typeof window !== "undefined" && typeof document !== "undefined") {
  startShell();
}
