# local-product-001 — 로컬 합성 CRUD·소유권·익명 신고

- 실행: 2026-12-02 KST, Windows PowerShell, Python 3.12 + Django 5.2/pytest, 기존 `codygallery-sp01` 개발 가상환경.
- 대상: `spikes/sp-05/django_oauth.py`, `local_product.py`, `tests/test_local_product.py` 및 SP-05 기존 테스트.
- 증거: [JUnit](test-results.xml). `python -m pytest spikes/sp-05/tests -q --junitxml=spikes/sp-05/evidence/local-product-001/test-results.xml` → **80 passed, 122 subtests passed**.

## PASS 범위

- 실제 Django SessionMiddleware/CsrfViewMiddleware와 일회용 별도 SQLite. Discord HTTP는 `Transport` mock만 호출하며 외부 네트워크 요청 없음.
- OAuth 로그인 세션을 모의 주입한 뒤 등록·수정 POST마다 Discord 길드 가입 상태를 재조회. 비가입·탈퇴/429/CSRF/Origin 차단, 최초 정책 동의, 필드 50/100자 경계, 동일 URL 중복, 타인 수정 거부와 숨김 상태 보존, URL 실질 변경 시 revision 증가·추천 해제. 타인 요청에서는 외부 URL 검증기를 호출하기 전에 소유권을 거부.
- 인증 유효·소유자 일치 시 Discord 탈퇴 상태에서도 본인 작품 로컬 삭제 요청을 수용하고 타인 삭제를 거절. `202`는 외부 CDN 삭제 완료를 뜻하지 않음.
- 익명 방문자 7일 HMAC 서명 쿠키(`Secure`, `HttpOnly`, `SameSite=Lax`), 24시간 작품별 신고 중복 거부, 서로 다른 작품·쿠키 독립성, 키 변조·기간 만료·사유/비공개 작품 거부, POST CSRF 요구. 단일 파일 SQLite `BEGIN IMMEDIATE`로 같은 방문자/작품 **동시 20회 중 1건만 202, 나머지 19건 409**. 신고 본문에는 쿠키 원문이나 IP·지문 없음. 별도 호출 가능한 만료 중복키 정리 확인.
- 독립 검토 보완: 삭제된 작품의 `INTEGER PRIMARY KEY`가 재사용될 수 있어 `AUTOINCREMENT`로 변경. 마지막 A 작품 삭제 후 소유자가 다른 B를 등록하고 **B가 다른 신규 ID**를 받는 것과 A의 과거 신고 GET/POST·수정·삭제 요청 모두 `404` 반환 확인. 쿠키 HMAC 서명은 비교 전 정확한 소문자 hex 64자 검사(비ASCII 서명 POST `403`, GET 새 쿠키 `200`), 작품 이름은 원문 길이 50자 제한(공백 1000개+문자 거부) 확인.
- 공개 카드 직렬화는 `id/name/url/owner/description/origin`만 포함하고 Discord ID·토큰·신고 키·숨김 작품은 제외. SP-08 Card 생성자와 필드가 대응하도록 구성.

## 제한·차단

- 원격 Discord 앱/실 계정·가입/탈퇴, 제품 DB와 실제 학생 데이터, 외부 URL/HTTPS/Funnel, Cloudflare/Neon 쓰기·발행·삭제·복구는 **NOT_RUN**. Discord Test App/계정과 실사용자 E2E는 확인·승인 필요. 과금/신규 유료 자원 생성 없음.
- URL 검증기는 필수지만 테스트에서는 SP-06 오프라인 `normalize_url`만 연결했다. 실제 등록은 SP-07 안전한 접속 검사 필수. 작품 등록·수정·삭제의 `202 pending`은 영속 공개/긴급 제거 ACK가 아니며 SP-03/04/09 결속은 별도.
- 관리자 등록 제한·관리자 서버 가입 요건·탈퇴자 수정/갱신·본인 계정 삭제 후 제한 우회/개인정보 정책은 TBD-06/07 확정 전 **BLOCKED_POLICY**. 신고 만료 정리의 정기 예약·처리 완료 신고 90일 보관 및 운영 Discord 알림은 **NOT_RUN**. 방문 쿠키 삭제 후 재신고와 브라우저 프로필 복원 한계는 미검증.
- 운영 제품 ORM migration, 계정 인증 동의 화면 및 타 브라우저에서의 제3자 쿠키/CSRF UX, 실제 CDN 삭제 시간, 사용자 최종 E2E는 완료하지 않음. SP-05 전체 **IN_PROGRESS**.
