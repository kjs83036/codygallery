# funnel-https-001/002 — 로그인 이후 Funnel 공개 게이트 2회 실증

- 일시: 2026-11-30 KST. 연결된 Windows 개발 PC의 Tailscale CLI `Running`, 장치 Online, tailnet 연결, 실제 장치 이름의 `*.ts.net` DNS 확인. 기존 Serve/Funnel 구성은 시작 전 모두 `{}`로 비어 있었다.
- 검증 전제: [로컬 프록시](../../scripts/funnel_preflight.py)의 합성 Django, GET `/healthz/`·`/probe/`만 전달, 짧은 일회용 토큰 필수. 기존 Neon/Discord/AWS/학생 데이터와는 연결하지 않는다.
- 실행 도구: [run_funnel_https.py](../../scripts/run_funnel_https.py). 비밀 토큰·장치의 실제 DNS 주소·계정/로그인 URL은 출력 및 Git 기록에서 제외했다. 운영 환경변수 `DATABASE_URL`/`SP01_ENV`가 있으면 차단하고, 기존 Serve/Funnel 구성이 있으면 실행 전 중단한다.

## 실측 결과

| 시도 | 실제 실행 및 결과 | 정리 |
|---|---|---|
| [funnel-https-001](../funnel-https-001/result.json) | 실제 tailnet 로그인·로컬 합성 GET 200 **PASS**. `tailscale funnel --yes 18889` 실행 후 구성 생성 대기 **시간 초과 FAIL**. HTTPS 요청은 시작되지 못함 | Funnel/Serve `{}`, 리스너 종료 **PASS** |
| [funnel-https-002](result.json) | 같은 조건에서 CLI의 승인 안내를 비밀정보 없이 분류해 `funnel_requires_tailnet_enablement`: **BLOCKED_USER_APPROVAL**. 합성 GET 200 **PASS**, 실제 Funnel HTTPS **NOT_RUN** | Funnel/Serve `{}`, 리스너 종료 **PASS** |

재확인: Tailscale `Running`/online, Funnel `{}`, Serve `{}`, 포트 18889 LISTEN 없음. 기존 외부 공개 설정을 변경·삭제하지 않았고, 장치의 개인 이름과 생성한 비밀값을 증거 파일에 남기지 않았다. 본 실험의 실패는 **계정에서 첫 Funnel 사용을 허용하지 않은 상태**이며, 인증서 검증이나 외부 HTTPS 성능 실패가 아니다.

추가 검증: `spikes/sp-01/tests/` **pytest 9/9 PASS**(기존 Funnel 설정이 있으면 공개 프로세스를 시작하지 않는 회귀 테스트 포함), Python 구문 검사 PASS, 관련 Markdown 상대경로 링크 검사 PASS, `git diff --check` PASS. 별도 상태 조회에서도 공개 설정과 포트 리스너 0건을 재확인했다.

## 후속 게이트

Tailscale [Funnel 공식 안내](https://tailscale.com/docs/features/tailscale-funnel)에 따르면 첫 활성화 때 웹 관리 화면에서 Funnel 권한 및 HTTPS 허용을 승인해야 한다. Windows에서는 Administrator 콘솔도 요구한다. `tailscale funnel` 명령이 tailnet 정책을 변경할 때 기본값은 모든 tailnet 구성원에게 Funnel 사용 권한을 허용하므로 계정 정책의 범위를 사용자가 검토해야 한다. 계정 인증 자체는 **PASS**, 별도 **Funnel 정책 승인·필요 시 Windows 권한 상승**은 **BLOCKED_USER_APPROVAL**.

사용자 승인이 끝난 뒤 기존 정책 및 Serve/Funnel 구성을 다시 읽고 재시도한다. HTTPS 호스트 TLS 검증, 익명 403·인증 성공 200·미허용 경로/메서드 차단, 동일 URL에서 로컬 프로세스 교체 후 복귀, 공개 해제 후 외부 접근 불가를 실제 확인할 때까지 D-004는 **PROPOSED**, G-003/T-005는 **IN_PROGRESS**이다. 이 테스트에서 외부에서 독립적으로 접근 가능한지와 OAuth/CSRF/쿠키 정책까지 검증한 것은 아니다.
