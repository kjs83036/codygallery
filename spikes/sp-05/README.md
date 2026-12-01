# SP-05 — Discord 인증 및 Origin/세션 검증

- 기준: [`TECHNICAL_VALIDATION.md` 05-A~G](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- 상태: **IN_PROGRESS**. `origin-001` Django 테스트 클라이언트 15/15, [browser-https-002](evidence/browser-https-002/summary.md) 격리 Edge HTTPS 18/18 PASS에 이어 [local-product-001](evidence/local-product-001/summary.md)의 합성 SQLite 제품·신고·소유권 통합 계약까지 검증했다. 실제 Discord OAuth·서버 가입·Funnel을 통과한 브라우저 검증은 **NOT_RUN**.
- 기존 SP-01은 공개 합성 경로만 있으며 이 실험 앱과 별개다. 이 모형에는 실제 Discord 클라이언트 키, 토큰, 회원·학생 데이터, 외부 HTTP 호출, DB 쓰기가 없다.
- 합성 API origin은 `https://api.gallery-test.ts.net`, 외부 정적 페이지는 `https://gallery.pages.dev`, OAuth 공급자 역할은 `https://idp.invalid`로 **실제로 존재하지 않는 테스트 도메인**을 사용한다.

## 실행

이미 설치된 SP-01 개발 가상환경(Python 3.12 / Django 5.2 / pytest)을 사용한다. 프로젝트 루트에서 `python -m pytest spikes/sp-05/tests -q --junitxml=spikes/sp-05/evidence/origin-001/test-results.xml` 실행. SP-01과 SP-05는 서로 다른 Django 설정 모듈을 사용하므로 **각각 별도의 pytest 프로세스**에서 실행한다.

브라우저 실증은 [`browser_https_probe.py`](browser_https_probe.py)를 기존 가상환경에서 별도 실행하고 미존재 `evidence/<run-id>/result.json`에 결과를 남긴다. Git for Windows의 OpenSSL과 Edge가 필요한 **Windows 로컬 전용** 실험으로, 임시 자기서명 인증서는 테스트 브라우저에서만 신뢰 예외를 적용한다. 로그에 OAuth state를 기록하지 않고 `127.0.0.1` 외에는 바인딩하지 않는다.

## 시험 계약

- 05-A 일부: 5분 state 만료, 누락·불일치·재사용·잘못된 반환 경로 차단. 실제 Discord token 교환/`identify`, scope 및 서버 membership **NOT_RUN**.
- 05-E 일부: 서버 측 30분 유휴 경계(29:59 허용, 30:00 거부), 자동 heartbeat 유휴 시간 비연장, 안전한 POST의 활동 시간만 연장, 로그아웃 후 무효화, `Secure/HttpOnly/SameSite=Lax` 호스트 전용 세션·CSRF 쿠키. 브라우저 프로세스 종료·복구 실제 시험 **NOT_RUN**.
- 05-F 일부: 관리 POST를 같은 HTTPS origin에서만 처리하고, 별도 정적 origin의 POST와 HTTP/위조 proxy header를 거부. `ALLOWED_HOSTS` 강제 조회, CORS 미허용. 실제 프록시·Funnel·Discord 콜백·모바일 브라우저 **NOT_RUN**.
- 05-B/C 일부: 모의 Discord 가입 재조회·탈퇴·429/5xx 실패·타인 수정 거부. 05-D 일부: 탈퇴 상태에서도 세션이 유효한 본인만 로컬 합성 작품 삭제 요청 가능. 05-G 일부: `Secure/HttpOnly/SameSite=Lax` 7일 쿠키, 같은 방문자·작품 24시간 중복 거부, 동시 신고 20건 중 단 1건, 만료된 중복키 일괄 정리까지 로컬 검증. **실제 Discord 가입 및 과거 공개 URL 제거·계정 삭제·운영 신고 보관/정리는 NOT_RUN**. 정책 미확정(TBD-03/06/07)은 변경하지 않는다.

## 보안 경계

`origin_probe.py`는 **테스트 전용 코드**다. 고정 테스트 키, 메모리 세션, `synthetic-code-only` 가짜 OAuth 코드가 있으므로 운영 이미지 또는 공개 경로에 배포하면 안 된다. 운영 제품의 OAuth/CSRF/프록시/세션 구현을 대체하지 않으며, 상태는 [`RESULT.md`](RESULT.md)에서 확인한다.

## 로컬 제품·신고 연결 모형

[`local_product.py`](local_product.py)는 기존 [`django_oauth.py`](django_oauth.py)의 가입 검사를 등록/수정에 사용하고, 탈퇴자 본인 삭제에는 별도의 세션 신원 검사를 사용한다. 일회용 SQLite에 작품·최초 정책 동의·신고·방문자별 중복키만 저장한다. 작업 POST의 `202`는 **제품 공개·제거 완료가 아닌 합성 DB 변경 후 발행 대기**를 의미한다. URL 검증기는 의도적으로 필수 주입(미제공 시 `503`)이며 테스트에 주입한 SP-06의 `normalize_url`은 구문만 검사한다. 운영 등록에는 SP-07 실제 안전 접속 검사와 SP-04/09 삭제·발행/복원 결속이 별도로 필요하다.

익명 신고 GET은 같은 HTTPS 관리 origin에서 무작위 서명 방문자 쿠키를 만들고, 신고 POST는 쿠키·CSRF·Origin을 모두 확인한다. 쿠키는 발급 시각 기준 7일 고정 유효하며, 서명 형식·HMAC을 검증하고 신고 중복키만 HMAC으로 저장해 IP·브라우저 지문은 사용하지 않는다. 동시 신고는 SQLite `BEGIN IMMEDIATE`로 직렬화한다. 공개 작품 숫자 ID는 `AUTOINCREMENT`로 삭제 후 재사용을 차단한다. `purge_expired_dedupe()`는 예약 실행을 **별도로 연결해야 하는** 정리 계약이다. 쿠키 삭제 뒤 새로운 익명 방문자로 취급하는 한계 및 신고/개인정보 보관 TBD-07은 미결정이다.

프로젝트 루트에서 `python -m pytest spikes/sp-05/tests -q --junitxml=spikes/sp-05/evidence/local-product-001/test-results.xml`로 재현한다. 테스트는 모의 Discord transport, 별도 Django 세션 DB·제품 SQLite 및 합성 `.invalid` URL만 사용한다. 제품 등록 1분 3회 제안, 관리자 접근·수정 제한 정책, 실제 계정 삭제·긴급 CDN 제거는 이 모형에서 고정하지 않는다. 합성 공개 카드 필드는 SP-08의 `Card(name,url,owner,description,origin)`와 대응하지만 실제 정적 발행은 수행하지 않는다.
