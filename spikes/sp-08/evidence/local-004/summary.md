# SP-08 local-004 — 합성 반응형 카드·안내 팝업 키보드 검증

- 실행: 2026-12-02 KST, Python 3.12.10/Pillow 12.3.0/pytest 9.2.0 및 기존 Playwright+Microsoft Edge headless. localhost 합성 서버 이외의 외부 요청은 route.abort로 차단. 실제 등록/신고 전송 없음.
- [pytest XML](pytest-3.12.xml): **14 passed / 27 subtests passed**, 파일·이미지·참조·출력 HTML 및 `aria-label` 이스케이프·dialog 구조 검증.
- [Edge 원시 결과](browser.json): **27/27 PASS**. 320/390/600/601/800/920/921/1440px에서 각각 1/1/1/3/3/3/4/4열, 16:9, 가로 넘침 없음. 신고 버튼이 카드 내부에 표시됨. 시스템/수동 테마·지속성, 등록 안내 Enter로 열기·닫기·원래 버튼 포커스 복원, 320px 화면에 팝업 포함, 합성 신고 제목 문자 무해 출력·Escape/포커스 복원, 역할/레이블, 링크 새 탭/`opener=null`, 빈/대기/오류, JS 예외·XSS 대화상자 0.
- 화면 캡처: [320px 카드](cards-320.png), [390px 카드](cards-390.png), [601px 카드](cards-601.png), [1440px 카드](cards-1440.png), [390px 라이트](cards-light-390.png), [320px 키보드 등록 안내](dialog-320.png).
- **한계:** 안내 팝업은 제출 기능이 없는 접근성 실험이다. 실제 Discord 인증, 등록/신고 양식·오류·서버 승인, 전문 접근성 감사, Safari/Firefox 검증, 운영 CDN·이미지 삭제는 `NOT_RUN`이다. SP-08 전체 `IN_PROGRESS` 유지.
