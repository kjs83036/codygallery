# SP-05 Django OAuth 콜백·세션·가입 확인 계약 (2026-12-01~02 KST)

- [PR #46](https://github.com/kjs83036/codygallery/pull/46) `main` 병합. [실험 인증 모듈](../../django_oauth.py)은 실제 공급자 모듈의 code→token→user→guild 회원 확인 경로와 연결할 수 있도록 Django URLConf 미들웨어 경계 추가. 256비트 state·PKCE S256 세션 결속, RFC9207 `iss=https://discord.com`, 5분 state TTL·공유 저장소 원자 nonce_claim 필수, Host/HTTPS/Origin·CSRF와 서버 DB 세션 쿠키, 30분 idle·만료/로그아웃 및 각 등록/수정 시 guild 재조회/등록 정책 fail-closed 검증.
- 외부 전송을 모의한 [RequestFactory 회귀](../../tests/test_django_oauth.py) 및 [별도 Django Client·실제 임시 SQLite SessionMiddleware/CSRF 통합](../../tests/test_django_client_integration.py): SP-05 전체 **54 PASS·122 subtests PASS**, Django Client 독립 검증 8조건 PASS. 필수 CI에 SP-05 전체 pytest 추가 및 성공. 실제 Discord 웹 요청 0회, 운영 비밀/학생 데이터·제품 DB 접근 0회.
- **NOT_RUN:** 실제 Discord Developer App과 서버·테스트 계정 OAuth 동의/가입·탈퇴, 운영용 공유 영속 nonce 저장, HTTPS 안정 origin/프록시, 제품 모델/실제 작품/신고 CRUD·최종 사용자 E2E. 정책 TBD-06/07 미확정 범위를 임의 허용하지 않고 등록 정책 주입 실패 시 차단한다. 운영 앱 통합·P1 공개 판정 아님.

판정: **Django 실제 로컬 미들웨어·가짜 Discord 응답 경로 PASS / 실제 계정·제품 전체 E2E NOT_RUN / SP-05 IN_PROGRESS**.
