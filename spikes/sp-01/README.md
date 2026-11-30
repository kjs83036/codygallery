# SP-01 실험 v1
기준선: docs/TECHNICAL_VALIDATION.md 01-A~E, docs/P0_EXECUTION_PLAN.md §5.
실측 전 고정: 합성 25개, 동일 SVG/HTML, PC 1280×720 및 모바일 390×844; 공개 p95 LCP/첫 카드/링크 각각 2000ms 이하, 실제 휴면 p95 10000ms 이하(제안), warm 30회, 실제 cold 10회 이상, 제거 조건별 5회. nearest-rank p95, 실패 별도 기록. 로컬 초기 실험은 모바일 화면 크기만 에뮬레이션하며 네트워크 제한은 후속 검증. 실제 휴면 증거 없이 cold 표기 금지.
합성 링크 목적지는 자체 정적 fixture로 대체한다. 로컬 SQLite는 DB probe smoke 전용이며 Neon 검증이 아니다.
실행: 가상환경에 requirements-dev.txt 설치, python scripts/generate_fixtures.py, python -m pytest tests, python -m playwright install chromium. Docker build -t codygallery-sp01 . ; 로컬 정적 서버는 python -m http.server --bind 127.0.0.1 --directory public 8769. Django 로컬 컨테이너는 포트 8770:8000 (127.0.0.1 바인딩). 계측기는 --help 참조.
공개 배포 전 실제 무료 플랜과 초과 과금 위험 확인. Django 앱은 합성 전용이며 인증·안전 제어·제품 구현을 포함하지 않는다.

## 보완 실험 v2 (local-002)
동일한 합성 25개 페이지를 PC와 모바일에서 비교한다. 모바일 CDP 지연 150ms, 다운로드 200000 B/s, 업로드 93750 B/s. cold는 새 컨텍스트, warm은 사전 정상 요청 후 재사용. 로컬 정적 서버 max-age=300. 500ms 관찰 구간과 Resource Timing을 추가했다. 이미지 로딩 확인 및 두 프레임 후 카드 시각을 관찰한다. 링크 trial은 실제 클릭이 아니므로 별도 실제 새 탭 검증을 수행한다.
새 증거 디렉터리를 지정하여 `python scripts/run_browser_matrix.py --output evidence/<new-run>` 및 `python scripts/run_db_matrix.py --output evidence/<new-run> --image codygallery-sp01:local-002` 실행. DB 실험은 별도 Docker 컨테이너/네트워크를 만들고 정리한다. 고정 리소스 이름 충돌 시 중단한다. DB 실험은 실제 휴면이 아니라 정지 검증이다.
결과: [RESULT.md](RESULT.md). 클라우드 검증 전 [DEPLOYMENT_GATE.md](DEPLOYMENT_GATE.md) 참조.

## 자연 휴면 계측 보강

cloud-002에서 Render 공급자 로그 시계와 클라이언트 UTC의 직접 상관이 불충분한 것을 확인했다. 이후 Django 응답은 `X-Spike-Server-UTC`에 앱이 처리한 UTC를 포함하고 `measure_http.py`는 이를 `server_utc` 열로 저장한다. **계측 도입 이후의 신규 정식 자연 cold 표본**은 공급자 휴면 증거, 클라이언트 `started_at_utc`, 앱 `server_utc`를 같은 실행에서 함께 기록한 경우만 인정한다. 계측 도입 전 표본은 소급 예외를 원칙적으로 금지하되, client 시작시각과 공급자 자연 종료·재기동 로그가 있고, 같은 서비스에서 계측 도입 전후의 HTTP `Date` 지연과 도입 후 앱 UTC가 일관된 서버 시계 오프셋을 입증하며 보정된 재기동 시각이 해당 요청 구간 내부에 들어가는 경우에 한해 예외 인정할 수 있다. cloud-002 후보 #2만 이 전환 예외를 충족했고, 시작시각이 없는 후보 #1은 제외한다.

## 고정 HTTPS 후보의 합성 API 사전 검증 (funnel-local-002)

- `scripts/funnel_preflight.py --mode smoke --output evidence/<new-run>/result.json`은 Django 합성 WSGI와 토큰 접근 프록시를 **127.0.0.1 전용**으로 실행하며 네트워크 공개 없이 종료 후 정리한다.
- 별도 `--mode serve`는 로그인·계정 정책 사전 확인 이후 합성 Funnel 실험에서만 사용한다. 일회용 `SP01_FUNNEL_TOKEN`(32자 이상) 환경변수와 실제 확정된 `--public-host <node>.<tailnet>.ts.net`을 요구하며, `--duration`으로 최대 1800초로 제한한다. 인증 토큰과 실제 개인 계정 FQDN은 Git/실험 출력에 보관하지 않는다.
- 서비스는 허용된 GET `/healthz/`·`/probe/`만 프록시하고, 무토큰 403·미허용 경로 404·다른 Host 421을 반환한다. `DATABASE_URL` 또는 `SP01_ENV`가 있으면 실행을 거부한다. Django 원본 구현에 Discord OAuth·CSRF·실제 등록/관리 기능이 없으므로 이 사전 검증은 제품 보안 시험의 대체물이 아니다.
- 최신 12/12 PASS와 Tailscale 1.104.7 설치·인증 필요 상태는 [증거](evidence/funnel-local-002/summary.md) 및 [T-005 실행 계획](../../docs/AWS_TO_LOCAL_PLAN.md)에 기록한다.

## 로그인 이후 실제 공개 후보 사전 게이트 (funnel-https-002)

- [실제 시도·정리 결과](evidence/funnel-https-002/summary.md): 기기 연결은 완료됐지만 첫 Funnel 사용을 허용하는 **tailnet 정책 웹 승인**이 필요해 공개 TLS 검증은 BLOCKED. 기존 Serve/Funnel 구성과 시험 포트는 모두 비어 있음을 확인했다.
- 정책 범위·Windows 관리자 실행 전제를 사용자와 확인하고, 기존 공개 설정이 없는 상태에서만 `scripts/run_funnel_https.py --output evidence/<new-run>/result.json`으로 합성 전용 E2E를 재실행한다. 실험 스크립트는 비밀 토큰과 실제 계정 DNS를 결과 파일에 저장하지 않고, 예외 경로에서도 명시적 공개 설정 해제와 로컬 리스너 종료를 확인한다.

## HTTPS 활성화 후 Funnel 실증 (funnel-https-004)

- [실제 HTTPS/TLS·접근제어·재시작·종료 증거](evidence/funnel-https-004/summary.md): 9/9 PASS, 공개 설정과 로컬 서버 종료 PASS, 종료 이후 동일 장치 HTTPS 재접속 `ConnectionRefusedError` 확인. Windows 관리자 세션 없이도 이번 제한된 실험은 실행됐다.
- 계정 `JSON editor`의 `funnel` 권한(`autogroup:member`) 및 DNS HTTPS Certificates 설정은 **계속 활성화**되어 있다. 장치 이름은 인증서 발급 시 공개 CT 로그에 남을 수 있다. 실제 서비스 및 독립 외부망 검증은 아직 하지 않았다. 재실행할 때도 기존 Funnel/Serve 설정이 비어 있는지 반드시 확인한다.
