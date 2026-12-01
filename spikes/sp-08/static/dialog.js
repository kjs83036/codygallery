// 합성 화면의 등록·신고 안내 팝업: 실제 등록 및 신고 요청을 보내지 않는다.
(() => {
  const dialog = document.getElementById('info-dialog');
  const title = document.getElementById('dialog-title');
  const description = document.getElementById('dialog-description');
  const closeButton = document.getElementById('dialog-close');
  if (!dialog || !title || !description || !closeButton) return;
  let opener = null;

  const open = (button, heading, message) => {
    opener = button;
    title.textContent = heading;
    description.textContent = message;
    dialog.showModal();
    closeButton.focus();
  };

  document.getElementById('submit-info')?.addEventListener('click', event => {
    open(event.currentTarget, '작품 등록 안내',
      '작품 등록은 디스코드 서버 회원 인증 이후 사용할 수 있습니다. 현재 화면은 합성 UI 실험이며 등록 요청을 전송하지 않습니다.');
  });
  document.querySelectorAll('[data-report-title]').forEach(button => {
    button.addEventListener('click', () => {
      open(button, '작품 신고 안내',
        `작품: ${button.dataset.reportTitle}. 이 화면에서는 실제 신고가 접수되지 않습니다.`);
    });
  });
  dialog.addEventListener('close', () => {
    if (opener?.isConnected) opener.focus();
    opener = null;
  });
})();
