# SP-05 결과 — 진행 중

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
