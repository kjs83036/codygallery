# funnel-local-002 — Tailscale 설치 및 외부 HTTPS 전 루프백 접근 경계 검증

- 날짜: 2026-11-30 KST. 관련: G-003/T-005, D-004. 기존 저장소 기준 커밋 `2ae1e3c`.
- 목적: 무료 고정 HTTPS 후보인 Tailscale Funnel에서 시험할 **합성 Django API 전용** 루프백 프록시를 준비하고, 외부 연결 전에 접근 차단 및 자원 정리를 검증한다.
- 이 실행에는 Discord 계정·실제 DB·학생 데이터·AWS/Neon 서비스 변경이 없다.

## Tailscale 설치·계정 상태

- Windows 10 개발 PC에서 `winget show --id Tailscale.Tailscale --exact`로 Tailscale Inc. 공식 패키지 **1.104.7** 및 배포 관리자 SHA-256을 확인했다.
- `winget install --id Tailscale.Tailscale --exact --source winget --silent --accept-source-agreements --accept-package-agreements --disable-interactivity` 설치 **PASS**. 다운로드된 설치 관리자 해시 검증 성공.
- 설치 후 `Tailscale` Windows 서비스 **Running / Automatic**, CLI 버전 **1.104.7**.
- `tailscale status --json`에서 `BackendState=NeedsLogin`, tailnet 미연결, peer 0 확인. 앱은 **Welcome / Get Started** 화면이었으며 이용약관 동의와 본인 계정 로그인은 **사용자 조치 필요**. 개인 식별 정보·가입 URL·토큰은 Git에 저장하지 않았다.
- `tailscale funnel` 사용·tailnet 정책 변경·DNS/TLS 발급·공개 HTTPS 실측은 **BLOCKED_USER_AUTH / NOT_RUN**. 외부 공개를 승인한 결과로 판정하지 않는다.

## 로컬 합성 접근 제한 실측

- 도구: [funnel_preflight.py](../../scripts/funnel_preflight.py) 및 [회귀 테스트](../../tests/test_funnel_preflight.py).
- 준비된 Django SPIKE 앱을 프로세스 내부 WSGI로 `127.0.0.1` 임시 포트에서 실행하고, 프록시는 별도 `127.0.0.1` 포트에서만 수신. 정상 `/healthz/`·`/probe/` 두 경로만 허용한다.
- 토큰은 `secrets.token_urlsafe(40)`으로 일회성 생성하고 파일·출력·Git에 남기지 않는다. `DATABASE_URL`·`SP01_ENV` 등 실제 DB 환경 변수가 있으면 서버 시작 단계에서 거부하도록 했다.
- 원시 결과 [result.json](result.json): **12/12 PASS**. 익명·틀린 토큰 403, 정상 두 경로 200 및 `X-Spike` 표시, 미허용/쿼리 경로 404, POST 405, 의도하지 않은 Host 421, 위조 `X-Forwarded-*` 헤더가 있어도 정상 내부 Host 유지, 정확한 합성 `*.ts.net` Host만 200.
- `--mode serve --port 18889 --public-host probe.example-tailnet.ts.net --duration 20` 별도 프로세스도 일회용 환경 토큰을 사용해 **HTTP 200 PASS**. Windows 리슨 소켓의 `LocalAddress=127.0.0.1`만 확인했으며, 시험 후 해당 프로세스 중단, `18889` LISTEN 없음 확인. 예시 FQDN은 실존 사용자 계정의 주소가 아니다.
- 기존 `spikes/sp-01/tests/` 실행 **8/8 PASS**, Python 구문 검사·`git diff --check` PASS.

## 판정 및 다음 게이트

**로컬 인증/Host/경로 접근 경계 PASS**. 이 결과는 브라우저 기준 실제 HTTPS, Tailscale Funnel 공개, Discord OAuth/CSRF/Cookie, 프로덕션 인증·등록 안전성, 원격 DB 복원, AWS→로컬 도메인 연속성에 대한 PASS가 아니다.

다음 실행은 사용자 본인이 **Tailscale 앱 Get Started → 이용약관 확인 → 계정 로그인**을 완료한 뒤 진행한다. 외부 공개 전 `status`, 실제 노드의 `*.ts.net` 이름, MagicDNS/HTTPS/Funnel 허용 정책, 기존 Funnel 설정 유무를 읽기 전용으로 확인한다. 사전 게이트를 만족하면 합성 프록시에서만 공개 전/중/해제 후 접근 차단과 TLS를 검증하고, 공개 종료 시 CLI 설정과 리스너가 모두 정리됐는지 확인한다. 실제 이전 예정 PC의 정보는 별도로 필요하다.
