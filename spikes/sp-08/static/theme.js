// 합성 공개 화면: 테마 기본값은 시스템 설정, 수동 변경은 브라우저에 저장한다.
(() => {
  const root = document.documentElement;
  const button = document.getElementById('theme-toggle');
  if (!button) return;
  let stored = null;
  try { stored = localStorage.getItem('sp08-theme'); } catch (_) { /* 저장 불가 시 시스템 기본값 */ }
  if (stored === 'dark' || stored === 'light') root.dataset.theme = stored;
  const systemDark = window.matchMedia('(prefers-color-scheme: dark)');
  const current = () => root.dataset.theme || (systemDark.matches ? 'dark' : 'light');
  const update = () => {
    const dark = current() === 'dark';
    button.textContent = dark ? '라이트 모드' : '다크 모드';
    button.setAttribute('aria-label', dark ? '라이트 모드로 전환' : '다크 모드로 전환');
  };
  button.addEventListener('click', () => {
    const next = current() === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('sp08-theme', next); } catch (_) { /* 비영구 변경은 가능 */ }
    update();
  });
  systemDark.addEventListener?.('change', () => { if (!root.dataset.theme) update(); });
  update();
})();
