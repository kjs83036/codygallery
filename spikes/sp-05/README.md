# SP-05 — Discord 인증 및 Origin/세션 검증

- 기준: [`TECHNICAL_VALIDATION.md` 05-A~G](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- 상태: **IN_PROGRESS**. `origin-001`의 Django 테스트 클라이언트 15/15에 이어, [browser-https-002](evidence/browser-https-002/summary.md)에서 일회용 로컬 HTTPS 서버와 격리 Edge headless를 통해 **18/18 PASS**했다. 실제 Discord OAuth·서버 가입·Funnel을 통과한 브라우저 검증은 **NOT_RUN**.
- 기존 SP-01은 공개 합성 경로만 있으며 이 실험 앱과 별개다. 이 모형에는 실제 Discord 클라이언트 키, 토큰, 회원·학생 데이터, 외부 HTTP 호출, DB 쓰기가 없다.
- 합성 API origin은 `https://api.gallery-test.ts.net`, 외부 정적 페이지는 `https://gallery.pages.dev`, OAuth 공급자 역할은 `https://idp.invalid`로 **실제로 존재하지 않는 테스트 도메인**을 사용한다.

## 실행

이미 설치된 SP-01 개발 가상환경(Python 3.12 / Django 5.2 / pytest)을 사용한다. 프로젝트 루트에서 `python -m pytest spikes/sp-05/tests -q --junitxml=spikes/sp-05/evidence/origin-001/test-results.xml` 실행. SP-01과 SP-05는 서로 다른 Django 설정 모듈을 사용하므로 **각각 별도의 pytest 프로세스**에서 실행한다.

브라우저 실증은 [`browser_https_probe.py`](browser_https_probe.py)를 기존 가상환경에서 별도 실행하고 미존재 `evidence/<run-id>/result.json`에 결과를 남긴다. Git for Windows의 OpenSSL과 Edge가 필요한 **Windows 로컬 전용** 실험으로, 임시 자기서명 인증서는 테스트 브라우저에서만 신뢰 예외를 적용한다. 로그에 OAuth state를 기록하지 않고 `127.0.0.1` 외에는 바인딩하지 않는다.

## 시험 계약

- 05-A 일부: 5분 state 만료, 누락·불일치·재사용·잘못된 반환 경로 차단. 실제 Discord token 교환/`identify`, scope 및 서버 membership **NOT_RUN**.
- 05-E 일부: 서버 측 30분 유휴 경계(29:59 허용, 30:00 거부), 자동 heartbeat 유휴 시간 비연장, 안전한 POST의 활동 시간만 연장, 로그아웃 후 무효화, `Secure/HttpOnly/SameSite=Lax` 호스트 전용 세션·CSRF 쿠키. 브라우저 프로세스 종료·복구 실제 시험 **NOT_RUN**.
- 05-F 일부: 관리 POST를 같은 HTTPS origin에서만 처리하고, 별도 정적 origin의 POST와 HTTP/위조 proxy header를 거부. `ALLOWED_HOSTS` 강제 조회, CORS 미허용. 실제 프록시·Funnel·Discord 콜백·모바일 브라우저 **NOT_RUN**.
- 05-B/C/D/G: 서버 가입·소유권·삭제·신고 쿠키 및 중복 제한 **NOT_RUN**. 정책 미확정 항목(TBD-03/06/07)은 임의 확정하지 않는다.

## 보안 경계

`origin_probe.py`는 **테스트 전용 코드**다. 고정 테스트 키, 메모리 세션, `synthetic-code-only` 가짜 OAuth 코드가 있으므로 운영 이미지 또는 공개 경로에 배포하면 안 된다. 운영 제품의 OAuth/CSRF/프록시/세션 구현을 대체하지 않으며, 상태는 [`RESULT.md`](RESULT.md)에서 확인한다.
