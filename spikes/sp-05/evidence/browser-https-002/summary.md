# browser-https-002 — 로컬 TLS·Edge 인증 브라우저 검증

- 일자: 2026-11-30 KST. [최종 원시 결과](result.json) **18/18 PASS**, `local_https_listener_closed=true`. [이전 성공 측정](../browser-https-001/result.json)도 18/18이며, 002에서는 합성 OAuth state가 접근 로그에 출력되지 않도록 서버 로깅을 비활성화했다.
- Windows의 Git OpenSSL로 일회용 자기서명 `localhost` 인증서를 생성, 임의 포트의 `127.0.0.1`에만 TLS WSGI Django 합성 앱을 제공했다. Edge headless의 격리된 브라우저 컨텍스트에서 검증했고 자체 TLS 인증서는 **테스트 목적에 한해** 브라우저 신뢰 검사에서 예외를 적용했다.
- OAuth 시작/최소 `identify` scope, 잘못된 반환 경로·state·재사용 거부, 정상 가짜 콜백, 관리 화면 로딩, 세션/CSRF 쿠키의 Secure·HttpOnly·SameSite Lax 및 세션 만료 쿠키, JavaScript 쿠키 비노출, 누락 CSRF·다른 Origin의 POST 거부와 같은 Origin 정상 POST, 29:59/30:00 가상 시간 유휴 경계, 새 브라우저 컨텍스트의 로그인 부재, 로그아웃 무효화를 확인했다.
- 초기 실행에서 WSGI 스킴 전달 누락으로 HTTP 403이 발생했다. HTTPS WSGI scheme을 명시해 해결했다. 이어 Edge 주 화면의 HTTP 401 탐색을 Chromium 네트워크 오류로 처리하는 문제를 브라우저 컨텍스트 요청의 상태 조회로 변경했다. 두 중간 실패는 테스트 실행기 문제로 확인됐고 **운영 Django 앱 자체의 결함으로 판단하지 않았다**.
- **한계:** 실제 Discord 호출·동의 화면·서버 membership·토큰 교환, 외부 Funnel/TLS 인증서 검증, 브라우저 종료 후 기존 프로필 복원, 모바일·서드파티 쿠키 제약·사용자 등록/삭제·신고는 NOT_RUN. 브라우저의 새 비영속 컨텍스트는 동일 프로필 브라우저 복원을 대체하지 않는다. 실제 Discord 테스트 앱·서버 소유 환경 미확보.
- 인증 정보를 외부 서비스/공개 Git에 쓰지 않았다. 자기서명 키는 임시 폴더에서 폐기했고 테스트 리스너 종료를 확인했다.
