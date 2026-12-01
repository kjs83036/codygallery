# SP-05 결과 — 진행 중

## browser-https-001/002 — 로컬 TLS·Edge 실제 네트워크 경계 (2026-11-30 KST)

- [browser-https-002 원시 18/18 PASS](evidence/browser-https-002/result.json) · [실험 범위·오류 기록](evidence/browser-https-002/summary.md). `127.0.0.1`의 일회용 자기서명 HTTPS와 격리 Edge headless에서 가짜 OAuth 시작/콜백/state 재사용, Origin·CSRF 거부, 세션/CSRF 쿠키 및 JS 비노출, 유휴 29:59/30:00, 새 브라우저 컨텍스트·로그아웃 후 차단을 확인했다. 임시 인증서·리스너 종료 PASS.
- 기존의 메모리 Django Client **15/15 PASS**에 추가한 실 HTTP(S)/브라우저 검증이다. 초기 테스트 서버 HTTPS WSGI scheme 전달 누락과 HTTP 401의 Edge 탐색 실패 취급을 수정해 재검증했다.
- **실제 Discord OAuth·서버 가입 확인·동의 화면·실제 신뢰 인증서와 Funnel, 브라우저 프로필 복원 및 신고는 NOT_RUN.** 테스트용 Discord 앱·서버 소유/구성이 확인되지 않아 SP-05 **IN_PROGRESS** 유지.

## origin-001 (2026-11-30 KST)

- **PASS, 로컬 합성 범위:** Django 5.2 모형에 대한 pytest **15/15**. 증거: [`test-results.xml`](evidence/origin-001/test-results.xml), [`test_origin_probe.py`](tests/test_origin_probe.py), [`origin_probe.py`](origin_probe.py).
- 검증: 가짜 OAuth state 누락/불일치/5분 만료/재사용, 외부 복귀 URL, 쿠키 `Secure/HttpOnly/SameSite/Lax` 및 브라우저 종료용 세션, 30분 유휴·자동 요청 비연장·정상 활동 연장·시계 역행 시 차단, CSRF 누락/교차 Origin, 위조 `X-Forwarded-Proto`, 다른 노드 `Host`, 로그아웃.
- **발견 및 수정:** 초기 가짜 다른 Tailscale 호스트명 테스트는 302로 실패했다. Django가 `ALLOWED_HOSTS`를 실제로 검증하도록 `request.get_host()` 호출을 추가한 뒤 동일 테스트를 다시 실행해 PASS.
- 이 테스트는 `django.test.Client`의 `secure=True`와 가상 시간을 사용한다. 실제 TLS/프록시/브라우저/Discord 네트워크는 사용하지 않았으며 30분의 실제 대기나 브라우저 종료 여부를 검증하지 않았다.
- **05-A/05-E/05-F 부분 검증에 한정**, SP-05 전체 **IN_PROGRESS**. 05-B/C/D/G는 NOT_RUN. 운영 HTTP 쿠키 정책 및 Discord OAuth redirect URI를 확정한 것이 아니다.

## 후속 게이트

1. 소유·승인된 Discord 테스트 앱/서버/계정에서 가입·비가입·탈퇴·예외 흐름과 scope/콜백 및 권한 결정표 검증(05-A~D).
2. 실제 테스트 브라우저/별도 PC에서 Tailscale Funnel HTTPS, CSRF·쿠키·로그아웃·OAuth 복귀를 검증(05-E/F). 노드 간 FQDN 연속성은 별도 T-005 시험.
3. 7일 익명 쿠키와 24시간·동시 20회 신고 중복 제한(05-G), TBD-03/06/07에 의존하는 경계 승인 후 검증. 기존 Neon/실제 Discord 앱 설정은 변경하지 않는다.

## discord-provider-local-001 — 실제 Discord OAuth 공급자 프로토콜 모듈 (2026-12-01)

- [Discord OAuth 프로토콜 모듈](discord_provider.py) 및 [계약 회귀](tests/test_discord_provider.py) 추가. 공식 `/api/oauth2/token` 코드 교환, `/api/v10/users/@me` 식별, `/api/v10/users/@me/guilds/{id}/member` 서버 가입 조회를 구현했다. 최소 `identify guilds.members.read`만 요청한다. 외부 HTTP를 보내지 않는 mock 회귀 **15/15 PASS**, 기존 SP-05 합성 전체 pytest **30 PASS / 76 subtests**.
- 고정 Discord HTTPS·TLS 검증, 리다이렉트·응답 과대·변조·401/403/429/5xx 차단, 탈퇴 404와 토큰 비노출 계약을 검증했다. [필수 CI](../../.github/workflows/sp10-synthetic-ci.yml)에 공급자 단위 테스트를 추가했다([PR #42](https://github.com/kjs83036/codygallery/pull/42)).
- **NOT_RUN:** 실제 OAuth 앱/계정·소속 서버 가입/탈퇴·사용자 동의 화면, Django 상태/PKCE/iss 세션 결속과 callback, 작품/신고/소유권 DB, 고정 공개 HTTPS 및 전체 제품 E2E. 공급자 단독 코드를 실제 인증 성공으로 오인하지 않는다. 사용자 최종 E2E는 별도. SP-05 `IN_PROGRESS` 유지.

## django-oauth-local-001 — Django 미들웨어·Discord 모의 콜백 통합 계약 (2026-12-01~02 KST)

- [증거](evidence/django-oauth-local-001/summary.md): [PR #46](https://github.com/kjs83036/codygallery/pull/46) CI 성공·main 병합. 안전 HTTPS/Host·state+PKCE S256·Discord issuer·5분 한 번 쓰는 원자 nonce·서버 DB 세션/CSRF·30분 idle/로그아웃, 매 등록·수정 POST의 길드 가입 확인과 제한 정책 fail-closed를 구현했다. 실제 **Django SessionMiddleware/CsrfViewMiddleware+임시 SQLite Client** 및 외부 Discord 모의 전송에서 **SP-05 54 PASS·122 subtests**, 별도 Client 통합 8조건 PASS.
- 실제 Discord 앱/사용자 동의·가입/탈퇴, 서비스 코드 URLConf·제품 DB/작품·신고·소유권, 안정 HTTPS origin·공유 영속 원자 nonce·사용자 최종 E2E는 **NOT_RUN**. 실제 개인정보/운영 인증 값 미사용, SP-05 전체 `IN_PROGRESS`.

## local-product-001 — 합성 SQLite 제품·소유권·신고 쿠키 (2026-12-02 KST)

- [검증 범위·실패 경계](evidence/local-product-001/summary.md) · [pytest JUnit](evidence/local-product-001/test-results.xml). 기존 Django 인증 게이트에 세션 신원 기반 `protect_identity`를 추가하고, 분리된 일회용 SQLite의 최초 등록 동의·작품 등록/수정·URL 중복·소유자 삭제·24시간 신고/익명 7일 서명 쿠키를 실험했다. 등록·수정은 Discord 가입 조회 모의, 본인 작품 삭제는 유효한 세션 신원·소유권 검사로 수행한다. 합성 조회는 SP-08 카드 필드에 맞춘 허용 필드만 반환한다.
- **PASS (로컬 합성 범위):** SP-05 전체 **80 PASS / 122 subtests**, 새 합성 제품/신고 경계 26조건. SQLite 트랜잭션에서 동일 쿠키·작품 **동시 20건 중 1건만 신고 접수**, 24시간 경계·7일 쿠키 변조/만료·CSRF/Origin 거부, 탈퇴 상태 본인 삭제와 타인 거부, 50/100자 원문 경계, 중복 URL 및 숨김 작품 수정·URL 변경/추천 해제, 타인 요청의 외부 URL 검사 선행 차단, 방문자 식별 키 정리 등을 확인했다. 독립 검토 후 **작품 ID 재사용 위험**을 SQLite `AUTOINCREMENT`로 차단하고 A 삭제→B 등록→오래된 A 신고·수정·삭제 거절, 비ASCII 서명 쿠키의 500 오류 차단, 앞뒤 공백으로 50자 제한 우회 차단을 추가 재검증했다.
- **NOT_RUN/BLOCKED:** 실제 Discord 테스트 앱·인증 사용자·길드 탈퇴 및 공인 HTTPS/Funnel E2E, 제품 PostgreSQL·기존 Neon, SP-07 실제 URL 접속 확인, SP-04 긴급 CDN 제거·SP-09 복원, 관리자/계정 삭제·등록 제한(TBD-06/07), 신고 보관/예약 정리, 발행 최종 ACK 및 운영 인수 시험. SQLite 모형과 `202 pending` 응답을 실제 공개 완료로 간주하지 않는다. SP-05 전체 **IN_PROGRESS** 유지.
