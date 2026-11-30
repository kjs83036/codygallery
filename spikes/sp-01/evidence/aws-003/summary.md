# aws-003 — 관찰 유휴, 분리 Neon TLS, 임시 공개 HTTPS 실측

- 기준일: 2026-11-30 KST, 원시 UTC는 CSV의 `started_at_utc` 기준. T-004 / SP-01 01-F 후속.
- 소스 기반: `feat/sp-01-cloud-spike`의 `spikes/sp-01/` 합성 앱. 기존 EC2/Django 컨테이너 한 대를 유지했다. 계정 정보, EC2 주소, DB 연결 URI, 일회용 접근 토큰, 터널 URL은 Git에 포함하지 않는다.
- p50은 표본 중앙값(`statistics.median`), p95는 사전 규약인 nearest-rank `ceil(0.95*n)`. 서로 다른 네트워크·캐시·TLS 조건의 수치를 단순 우열 비교하지 않는다.

## 1. AWS 서비스별 실제 청구 후속 (01-E)

- CloudShell Cost Explorer `2026-11-29~30` 일별 조회는 `Estimated=True`; 11/30에는 서비스별 그룹이 아직 비었고, 11월 월별 조회에서도 **EC2 Compute USD 0**, **EC2 - Other USD 0.0000006341**, VPC USD 0(모두 잠정 표시)이었다. 서비스별 **새 EC2/EBS/IPv4 실사용액은 아직 분리 확인 불가**.
- 기존 AWS Budgets는 [aws-002](../aws-002/summary.md)의 월 실제 비용 **USD 0.017**, `IncludeCredit=False`, 이메일 알림 실수신 증거가 있다. 이 USD 0.017을 이번 EC2 비용으로 귀속하지 않는다.
- Free Tier API의 잔여 USD 121.15·2027-02-25 19:22 KST 만료도 aws-002 관찰값이다. 이번 aws-003에서 새로운 크레딧 차감액의 시계열은 아직 확인하지 못했다. AWS Cost Explorer 데이터는 공급자 측에서 보통 최소 하루 주기로 갱신되며 결산과 다를 수 있다.
- 결론: **비용 경보 실수신 PASS 유지, 개별 청구 반영은 IN_PROGRESS**. 사용량 미반영을 0원 운영으로 해석하지 않는다.

## 2. 실행 중 EC2의 장시간 관찰 유휴 후 첫 요청

- **마지막으로 확인한 수동 HTTP 시각**: 2026-11-30 04:31:46 UTC. EC2 Docker는 그 뒤 재부팅/컨테이너 재시작 없이 가동 중이었으며, 인터넷에 직접 공개된 HTTP 포트는 없다. 로그는 Gunicorn 접근 기록을 제공하지 않으므로 미관측 내부 요청이 절대 없었다고 증명하지는 않는다.
- `2026-11-30 05:02:02 UTC`부터 Windows PC→기존 EC2 SSH 터널→루프백 Django로 호출. 마지막 관찰 요청 기준 간격 **30.22분**. 요청 전 별도의 Django HTTP 헬스체크를 하지 않았다.
- [원시 31회](idle-first-and-warm-31.csv): 첫 `/healthz/` **29.798ms, HTTP 200, PASS**. 이후 30/30 응답 PASS, p50 **126.269ms**, p95 **156.286ms**, max **174.266ms**. 31개 각각의 `started_at_utc`, HTTP 상태, 응답 마커 및 서버 UTC를 기록.
- 이는 **실제 EC2 가동 중 idle gap**을 관찰한 결과다. AWS가 서버를 자동 절전시켰다가 시작했다는 증거도 아니고, Render 자연 cold 01-C 표본과 동등하지 않다.

## 3. 별도 Neon PostgreSQL TLS 검증

- 기존 Neon `codygallery` 프로젝트와 별개의 무료 조직 프로젝트 **`codygallery-sp01-aws-tls-isolated`**를 새로 생성. **AWS Singapore**, PostgreSQL **17**, DB `sp01_tls_probe`, 연결 대상은 이 프로젝트의 `production` 브랜치뿐이다. 기존 Neon 데이터/컴퓨트/스키마 변경 없음.
- 접속 URI는 Windows 연결 UI에서 클립보드로 복사해 **일회성 SSH 표준 입력**으로 기존 EC2 Docker 내부 Python에 전달하고 즉시 클립보드 덮어쓰기. 코드·CLI 인수·CSV·로그에 비밀번호를 남기지 않음.
- `psycopg 3.3.9`에서 `sslmode=verify-full`, 시스템 CA 번들 경로 지정 및 libpq `conn.pgconn.ssl_in_use`로 실제 **클라이언트 TLS 확인 PASS**. Neon 프록시 뒤의 `pg_stat_ssl`은 이 세션 TLS를 직접 반영하지 않을 수 있으므로 최종 TLS 판정에서 제외.
- [원시 60회](neon-tls-60.csv): **TLS 신규 연결 + SELECT 1, 30/30 PASS** (p50 **621.720ms**, p95 **637.024ms**, max **641.990ms**); **연결 재사용 SELECT 1, 30/30 PASS** (p50 **67.561ms**, p95 **135.140ms**, max **135.168ms**).
- 첫 통신은 새 프로젝트 직후이고 정상 연결 확인이다. Neon의 **자연 scale-to-zero 이후 첫 요청**과 **강제 DB 장애**는 이 표본으로 증명하지 않는다. 기존 [cloud-014](../cloud-014/summary.md)의 Neon 다른 리전/경로 결과와 혼합 금지.
- 초기 프로토타입에는 TLS CA 미지정 시 `OperationalError`와 원격 표준 입력의 Windows 기본 인코딩 시 `SyntaxError`가 있었다. 시스템 CA를 명시하고 SSH 입력을 UTF-8로 전송해 해결. 수정 뒤 60/60 PASS를 원본으로 보존. 오류 상세에 URI가 포함될 수 있어 실패 로그의 원문은 저장하지 않았다.

## 4. 임시 외부 HTTPS 테스트

- Cloudflare 공식 Docker 이미지 `cloudflare/cloudflared:2026.11.0`로 서버 내부에서 **Quick Tunnel** 실행. EC2 보안 그룹에 80/443을 열거나 새 AWS 리소스를 생성하지 않음. Cloudflare → EC2 임시 터널 → `127.0.0.1:18080`의 일회성 Python 프록시 → `127.0.0.1:8000` Django 합성 API 경로.
- 프록시는 `GET /healthz/`, `/probe/`, `/readyz/`만 전달하고, 임의 생성한 토큰을 제공하지 않으면 **403**, 토큰이 있어도 허용되지 않은 경로는 **404**. 공개 URL·토큰은 어디에도 기록/공유하지 않았다. 서버에서 실행된 컨테이너는 cap drop, read-only, 메모리·CPU 제한 및 자동 제거로 구성했다.
- Windows 표준 TLS 인증서 검사(`ssl.create_default_context`)를 통과한 외부 HTTPS 요청으로 [원시 60회](https-health-probe-60.csv) 수집: `/healthz/` **30/30 PASS**, p50 **48.475ms**, p95 **83.138ms**, max **98.099ms**. `/probe/` **30/30 PASS**, p50 **56.677ms**, p95 **75.935ms**, max **305.103ms**.
- 후속 본문 검증 강화 후 독립 임시 터널로 재실행: [v2 원시 60회](https-health-probe-60-v2.csv)는 `/healthz/` p50 **54.838ms**, p95 **76.228ms**, max **102.429ms**; `/probe/` p50 **59.212ms**, p95 **318.258ms**, max **21,100.122ms**. **21.1초 성공 응답 1개를 원본 그대로 보존**한다. 일시적 경로/터널/네트워크 지연의 원인은 확정되지 않았다.
- 이상 표본을 고려해 새 임시 터널로 한 번 더 재현 확인: [v3 원시 60회](https-health-probe-60-v3.csv)는 `/healthz/` p50 **54.268ms**, p95 **70.197ms**, max **72.374ms**; `/probe/` p50 **57.362ms**, p95 **74.274ms**, max **324.498ms**. 세 실행 합계 **180/180 정상 응답**이며, 1초 초과는 v2의 한 표본뿐이다. 각각 새 URL·터널 조건이므로 통계를 한 모집단으로 합쳐 장기 가용성을 주장하지 않는다.
- 실험 종료 후 Quick Tunnel Docker 컨테이너 **중지/자동 제거 PASS**, 프록시 프로세스 종료와 PID 파일 삭제 **PASS**. 재조회 `docker ps`에서 기존 `codygallery-sp01` 컨테이너 한 개만 실행, `ss -ltn`에서 임시 18080 포트 없음, 기존 `/healthz/` 루프백 200 확인.
- **제한:** Quick Tunnel 주소는 임시이며 재실행 시 변경되고 가용성 보장이 없다. 토큰으로 보호한 합성 API의 기술 시험은 **정식 사용자 서비스용 안정 도메인, Discord OAuth·CSRF·쿠키, 권한 제어와 P1 보안 검증**을 대체하지 않는다. 이번 HTTPS 수치는 Cloudflare 경유이므로 이전 SSH/Render 직접 요청과 독립 조건이다.

## 5. 판정 / 미완료

| 항목 | 상태 |
|---|---|
| EC2 관찰 유휴 30.22분 후 첫 요청 | **PASS (활성 상태 재접속)** |
| 별도 Neon 실제 PostgreSQL `verify-full` TLS | **PASS, 60/60** |
| 임시 외부 HTTPS와 토큰·경로 차단·자원 정리 | **PASS, 3회 × 60 = 180/180 및 부정 케이스**. 단, 21.1초 지연 한 건 보존 |
| AWS 서비스별 최종 청구/잔액 변화 | **IN_PROGRESS**, 공급자 데이터 반영 필요 |
| 정식 지속 HTTPS 도메인·OAuth Origin·운영 앱 | **NOT_RUN**, P0/P1 게이트 필요 |
| 새 Neon 프로젝트 실제 장애·복구 / SP-04 긴급 제거 / SP-07 외부 URL 격리 | **NOT_RUN**, 별도 범위 검증 |

T-004 전체 **IN_PROGRESS** 유지. Render 자연 cold 01-C의 **p95 12.704초 FAIL**은 변경하지 않는다. 이후 AWS Cost Explorer/Billing 세부 데이터가 반영되면 새 시각·사용량·잔액 증거로 재확인한다.

참조: https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/ · https://docs.aws.amazon.com/cost-management/latest/userguide/ce-what-is.html
