# 결정 기록
## D-001 실험 구성 (PROPOSED)
T-002: 정적 공개면과 Django probe 분리. Pages/Workers 및 Render/Koyeb/Neon 후보를 비교한다. 단일 동적 공개면은 휴면 위험 비교 대상이다. 로컬 SQLite smoke는 PostgreSQL 실측을 대체하지 않는다. SP-03/04/07 및 다른 필수 실험 후 재평가. 클라우드 검증 IN_PROGRESS.

2026-11-29 local-002: 실제 PostgreSQL OFF 및 Django OFF에도 합성 공개 링크 정상. 동일 페이지 240회 성능 기준 충족. 정적 분리 후보 유지, 공급자 최종 채택 보류. [실험 결과](../spikes/sp-01/RESULT.md).

## D-002 카드 등록 없는 무료 후보로 제한 (ACCEPTED)
2026-11-29 사용자 결정: 카드 등록이 필요한 Koyeb를 SP-01 및 초기 운영 후보에서 제외한다. Cloudflare Pages, Render Free, Neon Free만 우선 실험한다. 실제 계정 관찰 및 제한은 [정책 비교](../spikes/sp-01/POLICIES.md). D-001의 공급자 비교 범위만 변경하며 정적 분리 설계와 최종 공급자 결정은 여전히 잠정이다. 클라우드 배포/실측 IN_PROGRESS.

2026-12-01 사용자 재확정: **과금 요소 0개가 절대 조건**이다. 무료 제공량이 있어도 결제 수단·구독 활성화·초과 사용량 자동 청구·자동 유료 전환 가능성이 있는 새 리소스는 설치·활성화하지 않는다. Cloudflare R2의 계정 구독이 비활성 상태이므로 실제 R2 실험은 **BLOCKED_ACCOUNT_SUBSCRIPTION**으로 중단하고, 이미지 저장 방식은 무과금 대안으로 재설계한다. 공개 GitHub 저장소에서 표준 Ubuntu Runner를 사용하는 읽기 전용 Actions와 Discord 테스트 웹훅은 새 유료 리소스를 만들지 않는다. AWS 기존 임시 자원도 크레딧/무료 기간만으로 무과금을 보장할 수 없으므로 사용량·만료 시점·자동 종료 대책을 별도 검증해야 한다. 이 추가 조건은 기존 실험 실측이나 D-003의 임시 이전 목표를 소급 변경하지 않는다.

2026-11-29 cloud-001 업데이트: Pages 및 Render Free 실제 배포, Neon Free 준비 조회 성공. 8개 정적 브라우저 조건에서 p95 기준 통과, 활성 API/DB 조회 60/60 성공. 정적 분리 후보를 유지하되 Render Ohio↔Neon Singapore 지연 및 서버 휴면·비용·안전성 미검증으로 최종 공급자 선택 보류. [증거](../spikes/sp-01/RESULT.md).

cloud-001 후속: Render를 실제 Suspend하여 `/healthz/` 503인 상태에서도 Pages 공개 링크 10/10 정상, 수동 Resume 후 Neon 준비 조회 200 확인. 이는 D-001 정적/동적 분리의 장애 독립성에 대한 추가 증거이지만 실제 자연 휴면, DB/Discord 장애, 안전 정책 구현을 대신하지 않는다.

2026-11-29~30 cloud-002~014 업데이트: Render 자연 유휴 종료·재기동과 `/healthz/`를 상관해 정식 cold **10/10**을 완료했다. 전환 예외 1건과 fully instrumented 9건의 nearest-rank p50은 **12.345초**, 평균 **12.286초**, p95는 **12.704초**이며 10/10 모두 10초를 초과해 01-C의 실험 제안 `cold p95 ≤ 10초`는 **FAIL**이다. 시작 UTC 없는 12.44초 후보와 cloud-007의 잘못된 marker 실행은 제외한다. 정적 공개면 2초 기준과 백엔드 강제 중단 시 공개 링크 독립 동작은 기존 PASS를 유지한다. Neon scale-to-zero `/readyz/`는 **5/5** 반복에서 총 응답 p50 **3.222초**, p95 **3.259초**, DB 구간 p50 **2.971초**, p95 **3.019초**를 확인했다. 이전 Cloudflare Pages 고유 배포 URL 접근 지속도 확인했다. Render를 단일 동적 공개면으로 전제하는 안은 이 cold 목표를 충족하지 못했으며, 정적 공개면 분리 후보와 최종 공급자 선택은 SP-01 잔여 및 후속 안전 검증 뒤 재평가한다. [증거](../spikes/sp-01/RESULT.md).

## D-003 AWS 임시 백엔드 → 보유 컴퓨터 이전 (ACCEPTED)
2026-11-30 사용자 결정, 관련 목표 G-001/G-003 및 T-002/T-004~006. **Cloudflare Pages 공개면 유지 + AWS EC2에서 Django 합성 백엔드 우선 검증 + AWS 6개월 무료 플랜 종료 전 보유한 로컬 컴퓨터로 이전**하는 운영 방향을 채택한다. 정적 공개/관리 분리와 월 0원 목표는 유지하고, Koyeb 제외(D-002)도 유지한다. Render 실측 및 01-C FAIL은 비교 증거로 보존한다.

- **근거:** 로그인된 AWS Billing 콘솔에서 6개월 Free Plan 활성·잔여 89일(2026-11-30 기준), 비용 예산 1개·이상 탐지 모니터 1개 활성, 서울 리전 EC2 인스턴스 없음 확인. AWS EC2의 일반 상시 실행은 Render Free 자연 휴면을 피할 후보지만 EC2 배포·속도·실제 사용료는 **NOT_RUN**. 계정 번호·크레딧 상세·결제 정보는 공개 Git에 기록하지 않는다.
- **대안:** Render Free 계속 사용(휴면 지연), AWS 기간 중 임시 백엔드 사용 후 로컬 이전(채택), 즉시 로컬 이전(현재 인프라/HTTPS/보안 준비 미검증). 비용·가용성·보안 증거가 부족하면 AWS EC2 사용을 보류하고 대안 재검토.
- **미확정:** EC2 인스턴스/리전/관리 HTTPS 도메인, AWS→Neon RTT, DB/이미지 저장소, 로컬 서버의 공인 접근 방식과 이전 시점, Free Plan 실제 만료 시각. 크레딧 자체 만료일은 Free Plan 기간과 별개이며 잔여 크레딧이 있어도 무료 플랜 종료 가능.
- **검증 및 경계:** [AWS→로컬 이전 실행계획](AWS_TO_LOCAL_PLAN.md)의 T-004~006으로 관리. 신규 유료 자원·플랜 전환·청구 위험 작업을 계획만으로 허가하지 않음. 기존 Neon 데이터·Cloudflare 이전 배포, 외부 URL 격리·긴급 제거·개인정보 삭제 기준 유지. 실제 서비스 공급자 최종 선정과 P1 공개는 P0/P1 필수 게이트 통과 후 별도 판정.

2026-11-30 AWS-001 후속: 사용자가 서울 EC2 `t3.micro` 1대/gp3 8GiB/필요 시 IPv4 크레딧 사용을 명시 승인했다. 인바운드는 단일 운영 PC /32의 SSH만, IMDSv2 required, CPU standard, 암호화 gp3로 생성했다. 최초 cloud-init 패키지 충돌은 수정 후 동일 서버에서 수동 재실행했으며, 합성 Django Docker·SSH 터널 warm API 90/90 및 OS 재부팅 자동 복귀 PASS. 이로써 앞의 **배포 NOT_RUN 관찰은 당시 시점의 기록**이고 현재 T-004는 **IN_PROGRESS**다. 장시간 유휴/공개 HTTPS/Neon 실연동/실제 청구는 여전히 미검증이다. [aws-001 증거](../spikes/sp-01/evidence/aws-001/summary.md).

2026-11-30 AWS-002 후속: AWS Free Tier API의 Free Plan **실제 만료 2027-02-25 19:22 KST**, 예상 잔여 크레딧 USD 121.15를 확인했다. 2027-02-11까지 로컬 이전을 마치는 **14일 전 목표를 일정 기준**으로 삼되, 잔액 소진 시 더 앞당긴다. AWS Credits 화면의 개별 크레딧 만료 2027-08-25는 Free Plan 만료를 연장하지 않는다. 비용 예산이 크레딧을 포함(`IncludeCredit=True`)해 사용료를 상쇄하고 있음을 발견해 **False로 수정**했고, 월 비용 USD 0.017/`ALARM`/실제 메일 수신을 확인했다. 이는 D-003의 비용 검증 경계를 부분 해소하지만 EC2 세부 청구·장시간 유휴·HTTPS/Neon 실증을 대신하지 않는다. [aws-002 증거](../spikes/sp-01/evidence/aws-002/summary.md).

2026-11-30 AWS-003 후속: 기존 EC2 운영 중 30.22분 관찰 유휴 후 최초 API 200, 별도 Neon Singapore PostgreSQL 17로 `verify-full` TLS 60/60, 임시 Cloudflare Quick Tunnel을 통한 합성 API HTTPS **3회 × 60 = 180/180** 정상 응답 및 무토큰 403·경로 404를 실측했다. v2에서 성공 응답 **21.1초 지연 1건**을 보존해 임시 HTTPS의 장기 응답 보장을 주장하지 않는다. 터널과 프록시는 완전히 종료했고, 실제 제품용 도메인/인증/공개 게이트를 대신하지 않는다. EC2/EBS/IPv4의 서비스별 청구는 Cost Explorer 잠정 정보에 반영되지 않아 T-004 **IN_PROGRESS**를 유지한다. [aws-003](../spikes/sp-01/evidence/aws-003/summary.md).

2026-11-30 AWS-004 후속: 새 격리 Neon DB의 자동 절전 `SUSPENDED` 상태에서 첫 `verify-full` 연결·조회 **1.087초 PASS**, 본인 PostgreSQL 세션의 `pg_terminate_backend(pg_backend_pid())`로 실제 단절·첫 재연결 **0.490초 PASS** 및 신규 연결 10/10을 확인했다. 기존 DB·타 세션·스키마는 변경하지 않았으며 Neon 컴퓨트 전체 장애는 시험하지 않았다. AWS CLI의 EC2 `running`, Free Plan 예상 잔액 **USD 121.15**, Budgets **USD 0.017**도 재확인했지만 Cost Explorer는 `Estimated=true`로 서비스별 실제 청구가 미반영. 별도 격리 DB를 통한 세션 수준 복구의 부분 PASS와 **T-004 IN_PROGRESS**를 유지한다. [aws-004](../spikes/sp-01/evidence/aws-004/summary.md).

2026-11-30 AWS-005·006 후속: [Bills 01-A/01-E](../spikes/sp-01/evidence/aws-005/summary.md)에서 EC2/공인 IPv4/gp3 사용량 합산 **약 USD 0.01674**와 크레딧 반영 후 잠정 결제 USD 0.00을 확인했다. [aws-006](../spikes/sp-01/evidence/aws-006/summary.md)에서도 14:51 KST 예상 결제 USD 0.00·Free Plan 유지·예산 자동 조치 0개를 확인했다. Cost Explorer `GetCostAndUsage`는 유료일 수 있어 추가 비용 조회에 사용하지 않는다. 최종 결산·차감 반영 미완료, T-004 **IN_PROGRESS**.

## D-004 고정 HTTPS·도메인 없이 로컬 공개 가능한 경로 비교 (PROPOSED)
2026-11-30, 관련 G-003/T-004~006. Cloudflare Pages 정적 호스트를 유지하면서 Django 관리/Discord OAuth용 **변경되지 않는 HTTPS origin**이 필요하다. 도메인 구매 없이 운영 가능한 후보를 먼저 검증하되 **채택·외부 공개는 보류**한다.

- **후보 A — Tailscale Funnel (`*.ts.net`):** 무료 Personal 플랜과 공개 HTTPS의 고정된 노드 DNS·포트포워딩 불필요 특성 때문에 무도메인 1차 실험 후보. MagicDNS/HTTPS/정책의 Funnel 허용과 설치·인증이 필요하다. 포트는 443/8443/10000, 대역폭 제한이 있어 장기 공개와 성능은 검증 필요. AWS→로컬 전환 때 **호스트 이름·OAuth 콜백의 연속성**과 노드 이름 관리, 장애 시 행동을 실측해야 한다. [Funnel](https://tailscale.com/docs/features/tailscale-funnel) · [무료 플랜](https://tailscale.com/pricing) · [고정 HTTPS 예시](https://tailscale.com/docs/use-cases/application-testing/share-local-dev-server-with-internet).
- **후보 B — 소유 도메인 + Cloudflare Named Tunnel:** 소유 도메인으로 `api.example.com`을 게시하는 표준 경로. 오리진 이전에는 유리하지만 **도메인 구매/관리 비용**이 월 0원 목표와 충돌할 수 있다. [공식 설정](https://developers.cloudflare.com/tunnel/get-started/).
- **후보 C — 무료 DDNS + 직접 HTTPS 프록시:** 도메인 비용은 낮출 수 있지만 ISP CGNAT/포트포워딩/변동 IP와 TLS 갱신·로컬 방화벽 관리 책임이 늘어난다. 향후 이전 대상 장비·회선 확인 전 선정 보류.
- **보류 대안 — `*.workers.dev` 프록시:** 도메인 없는 고정 URL을 받을 수 있으나 비공개 백엔드의 보안 연결, 쿠키/CSRF/OAuth 전달, 한도와 장애를 설계·시험해야 한다. [기본 경로](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/).

**선택 게이트:** 격리 합성 앱 시험 → HTTPS TLS/고정 URI·재연결·인증 실패 처리 → 안전한 역프록시 헤더, Origin/CSRF/Cookie 및 등록된 Discord 콜백([공식 OAuth](https://github.com/discord/discord-api-docs/blob/main/developers/topics/oauth2.mdx)) 검증 → AWS에서 로컬로 호스트 이전/콜백 전환 증거 → 운영 선택. 후보 A의 Tailscale 설치·계정 인증·공개·장기 계측은 **NOT_RUN**이며 실제 대상 PC 사양도 미확정. 현 개발 PC에는 `tailscale` 실행 파일이 발견되지 않았다.

2026-11-30 D-004 후속 검토: [Tailscale Funnel 공식 안내](https://tailscale.com/docs/features/tailscale-funnel)는 모든 플랜 사용 가능하지만 현재 **beta**이고 대역폭 제한이 있으며, [장치 이름 공식 규칙](https://tailscale.com/docs/concepts/machine-names)은 이름을 장치별로 유일하게 관리한다. 서로 다른 AWS·로컬 노드 사이에서 기존 `*.ts.net` 주소 유지가 자동으로 성립하지 않으므로, OAuth redirect URI 전환 또는 별도의 안정적 앞단 주소가 필요한지 확인한다. [Cloudflare Tunnel 공식 문서](https://developers.cloudflare.com/tunnel/get-started/)는 고정 공개 경로에 소유 도메인을 요구한다. 현재 개발 PC에서 TCP 443 연결 3/3과 합성 복원·컨테이너 교체 PASS, Tailscale 미설치로 외부 HTTPS **NOT_RUN**. [local-migrate-002](../spikes/sp-01/evidence/local-migrate-002/summary.md). 결정은 PROPOSED 유지.

2026-11-30 [funnel-local-002](../spikes/sp-01/evidence/funnel-local-002/summary.md): 앞선 미설치 상태는 **Tailscale 1.104.7 공식 winget 설치 및 서비스 실행 PASS**로 해소됐다. 합성 Django 루프백 프록시에서 토큰·Host·경로·메서드 및 위조 전달 헤더 12/12 PASS, 고정 포트 serve 루프백 HTTP 200/정리 PASS. 앱의 이용약관 동의 및 계정 인증은 사용자가 수행해야 하며 `NeedsLogin`으로 외부 Funnel 설정·실제 TLS 검증은 **BLOCKED_USER_AUTH**. 무료/성능/고정 주소 연속성은 여전히 미검증으로 D-004 **PROPOSED** 유지.

2026-11-30 [funnel-https-002](../spikes/sp-01/evidence/funnel-https-002/summary.md): 사용자가 기기 연결을 완료해 Tailscale `Running`·online·`*.ts.net` 장치 DNS를 확인했다. 기존 Serve/Funnel 설정 없이 합성 localhost 앱 정상, 실제 Funnel 활성화 시도 1회 시간 초과(FAIL) 및 원인 분류를 위한 재시도 1회에서 **첫 Funnel 사용을 위한 tailnet 웹 승인 요구(BLOCKED_USER_APPROVAL)** 확인. 두 번 모두 종료 후 공개 설정 `{}`·리스너 0. 공식 문서상 Windows Administrator 콘솔과 HTTPS/노드 정책 승인 필요. 기본 `funnel` 노드 권한이 tailnet 구성원 전체로 확대될 수 있어 실제 정책 변경은 사용자 승인 확인 전 보류한다. 실제 TLS/고정 URL·OAuth 실증은 NOT_RUN, D-004 PROPOSED 유지.

2026-11-30 [funnel-https-004](../spikes/sp-01/evidence/funnel-https-004/summary.md): 사용자가 Tailscale 정책 JSON editor에서 `nodeAttrs`의 `funnel` 권한을 일반 구성원에게 허용하고 DNS의 HTTPS Certificates를 활성화함을 확인. 첫 003 재시도는 HTTPS 미활성 상태에서 BLOCKED였으나 설정 후 004는 **합성 앱 공개 HTTPS TLS/Host 검증, 토큰 200·거부 403/404/405·같은 주소 재시작 복귀 9/9 PASS**. 명시적 공개 해제 뒤 Funnel/Serve `{}`·리스너 0, 같은 Windows 클라이언트 재접속 `ConnectionRefusedError` PASS. 실제 별도 외부 네트워크/장치, 이전 대상 PC, Discord OAuth/Origin/CSRF·운영 인증 및 고정 URL의 **노드 간 연속성은 NOT_RUN**. 계정 정책·HTTPS 기능 자체는 활성 상태 유지, DNS와 노드 FQDN이 인증서 CT 로그에 공개될 수 있음. 무도메인 HTTPS **기술 후보 적합성 강화**, 정식 채택은 **D-004 PROPOSED** 유지.

## D-005 백업 DB 스냅샷과 이미지 버전 결속 (PROPOSED)

2026-11-30, 관련 G-002/T-003 및 G-003/T-005. 백업 중 이미지가 바뀌면 `pg_dump`의 일관된 DB 시점과 이미지 파일의 시점이 달라질 수 있다. **DB/이미지 각각의 해시만 manifest에 저장해도 혼합된 이미지 쌍을 정상으로 오인**할 위험이 있다.

- **비교:** (A) DB 덤프와 현재 이미지들을 각각 해시 후 보관(시점 혼합 위험), (B) 쓰기를 완전히 중단해 복사(공개/관리 정지 영향), (C) DB 행에 이미지 SHA 또는 불변 버전을 고정한 뒤 같은 버전 파일을 복사(후보). 일관된 시점과 서비스 중 쓰기 유지 가능성을 함께 검증하기 위해 (C)를 합성 실험에서 선택했다.
- **실측:** [SP-09 경계 003](../spikes/sp-09/evidence/boundary-local-003/summary.md)은 export된 PostgreSQL snapshot 중 별도 writer 커밋 뒤 라이브 이미지 혼합을 거부하고, 불변 v1 이미지와 과거 DB를 신규 PG에 복원했다. 원자적 로컬 백업 디렉터리 게시·쓰기 장애·읽기 전용 mount·만료 경계 **29/29 PASS**, 원래 복원 **26/26 PASS**. 서명된 최신 안전 sequence를 재적용하기 전 공개 거부도 확인했다.
- **남은 위험·재검토:** 이미지를 실제로 저장할 외부 제공자, 버전 불변성·DB 이미지 SHA 갱신의 원자성, 백업 저장소 권한/신뢰된 manifest, 안전 기록의 영구 최신 sequence와 서명 키 보존, 공개 CDN 캐시/이미지 삭제, 개인정보 수명 정책과 실제 스케줄러가 정해지면 재검증한다. 현재 실험 구현은 운영 스토리지 선택이나 실제 배포 승인으로 해석하지 않는다. **PROPOSED 유지**.

## D-006 안전 변경 서명 원장·신뢰 체크포인트 분리 (PROPOSED)

2026-11-30, G-002/T-003·G-003/T-005. 복구용 DB 백업과 함께 되돌릴 수 있는 안전 변경 기록은 서명이 유효해도 **과거의 완전한 기록으로 교체되면 삭제/차단을 재노출**할 수 있다. 서명 자체만으로 최신 시점 보장이 되지 않는다.

- **비교:** (A) 백업 안의 서명 manifest만 검사(과거 정상본 재생 공격 가능), (B) 백업과 분리한 연속 서명 원장 및 독립된 신뢰 checkpoint·최소 sequence/공개 세대 바닥값을 검증(합성 실험 후보), (C) 제공자 객체 잠금·KMS·독립 보관/권한 및 안전 변경 원자적 이벤트 로그(운영 후보, 제공자·비용·키/권한 결정 필요).
- **실측:** [SP-09 복원 004](../spikes/sp-09/evidence/local-recovery-004/summary.md): Windows 개발 PC의 일회용 PG17 백업·새 DB 복원 **29/29 PASS**, Python 단위 **64 PASS/1 SKIP**. 원장 연속 서명·파일 해시·별도 HMAC checkpoint가 일치하고, 호출자가 공급한 최소 sequence 및 공개 세대 이상일 때만 안전 이벤트를 복원 DB에 재적용한다. 기록 누락·변조·미완료 게시·이전 세대·다른 키를 차단하고 별도 Python 프로세스에서 재검증했다.
- **채택 전 미충족:** 현 서명 원장·체크포인트 모두 **한 PC 같은 권한의 임시 폴더**, 키는 매 실행마다 생성·폐기, 최소 신뢰값도 합성 상수다. 모두 함께 rollback할 수 있으면 보호되지 않는다. 실제 독립 불변 스토리지, ACL과 키·최소 sequence 영구 보관·분실/회전/복구, 암호화(AEAD), 원자적 운영 이벤트 기록, 오프호스트·알림·월간 복구를 증명해야 한다. HMAC은 무결성 검증이며 백업 기밀성 암호화가 아니다. **PROPOSED** 상태를 유지하고 실제 서비스 공개에 적용하지 않는다.

## D-007 백업 묶음 AEAD 암호화·키 수명 (PROPOSED)

2026-11-30, G-002/T-003·G-003/T-005. 덤프·이미지는 서버 외 저장하더라도 제공자 계정이나 백업 매체가 노출될 수 있다. HMAC/해시와 저장소 권한만으로 백업 평문의 기밀성이 보장되지 않는다.

- **비교:** (A) 스토리지/디스크 암호화만 적용(제공자 관리자 및 해당 저장소 자격 탈취의 영향을 받을 수 있음), (B) 애플리케이션이 검증된 AEAD 라이브러리로 파일 묶음을 암호화하고 별도 키 보관/키 ID/회전 관리(합성 실험 후보), (C) 제공자 관리 KMS와 객체 암호화·조건부 접근·버전 잠금(운영 후보, 무료 제공 여부와 운영/키 복원 검증 필요).
- **실측:** [SP-09 AES-256-GCM 합성 복원](../spikes/sp-09/evidence/sealed-local-001/summary.md): cryptography 50.0.2, 고유 96비트 nonce, 인증 태그와 metadata AAD, manifest/이미지/DB 행 SHA 결속을 적용했다. 소유 일회용 PostgreSQL17에서 실제 암호화 백업→새 DB 복원→최신 삭제/차단 기록 재적용 **14/14 PASS**. 전체 단위 **85 PASS/1 SKIP**, 암호화 관련 21/21 PASS. 이전 키가 있을 때만 이전 세대의 백업이 복원 가능함을 확인했다.
- **제약·판정:** 현재 구현은 단일 PC의 소용량 메모리 합성 데이터(16MiB 제한)와 프로세스 임시 키만 처리한다. 실운영에서는 별도 실패 도메인의 키 보관·분실/회수/회전 절차, ACL·불변 저장소 및 대규모 스트리밍, 영구 안전 checkpoint, 일일/월간 예약 복구와 사용자 데이터 수명 정책을 별도 입증해야 한다. **PROPOSED** 유지, 운영 백업 방식과 공개 승인이 아니다.
- **후속 실증(2026-11-30):** [SP-09 key-scope-002](../spikes/sp-09/evidence/key-scope-001/summary.md)는 로컬 Docker의 백업/래핑키 복구 문서 상호 미노출·읽기 전용 **8/8 PASS**. [sealed-key-004](../spikes/sp-09/evidence/sealed-key-004/summary.md)는 **구 KEK→신 KEK DEK 재래핑 후 원래 암호문으로 신규 PG17 복원 19/19 PASS**, 회귀 24/24 및 전체 109 PASS/1 SKIP. 과거 래핑 문서가 외부 복사본에 남으면 구 KEK 철회가 불완전함을 확인했으므로, 운영 키 회전에는 전 복사본/보존 정책·권한/감사가 필요하다. 동일 PC·임시 메모리 KEK에만 해당하며 실제 키 보관·off-host 실패 도메인·KMS·ACL·재해 복원은 미검증. D-007 **PROPOSED 유지**.

## D-008 대용량 백업 청크 인증 암호화와 격리 복원 (PROPOSED)

2026-11-30, G-002/T-003·G-003/T-005. 기존 [소형 AES-GCM 묶음](../spikes/sp-09/sealed_backup.py)은 전체 파일을 16MiB 미만으로 메모리 적재하는 실험이어서 실제 DB 덤프 규모에 적합하지 않다. 단순 비인증 스트리밍 복호화는 잘린 끝부분·순서 변경을 놓치거나 미확정 DB가 공개될 수 있다.

- **대안:** (A) 파일 전체 AEAD로 메모리 적재(작은 입력에만 적합), (B) 임시 평문 파일을 만든 뒤 전체 파일 암호화(평문 보관/정리 위험), (C) 각 청크를 독립 AES-GCM nonce+번호·header AAD로 인증하고 **최종 청크 수·전체 바이트·SHA-256을 별도 인증된 종료 기록으로 결속**, 새 격리 DB에만 스트리밍 복원(실험 후보). 신뢰할 수 있는 외부 아카이브/헤더 다이제스트와 암호키는 분리 보관되어야 한다.
- **실측:** [SP-09 stream-pg-001/002](../spikes/sp-09/evidence/stream-pg-001/summary.md)에서 소유 일회용 PostgreSQL17의 pg_dump stdout을 256KiB 청크 22개·암호문 약 5.56MB로 암호화하고, 새 PG17 pg_restore stdin에 복호화해 **각 13/13 PASS**. 135,000행 합성 bytea payload·참조 SHA와 안전 상태 보존 확인. [청크 단위 테스트](../spikes/sp-09/tests/test_stream_backup.py) 29/29 PASS, 48MiB+17바이트 합성 스트림 메모리 peak 20MiB 미만, SP-09 전체 138 PASS/1 SKIP. 기존 키 래핑 계약 사용.
- **핵심 안전 경계:** 최종 종료 태그를 검증하기 **전에** 복원 파이프가 이미 청크를 받아 테이블/행을 만들 수 있다. 성공 반환 전에는 전체 백업을 신뢰할 수 없으며, 복구 장소는 반드시 새 미공개 staging DB여야 한다. 종료 태그·행/이미지 참조·최신 서명 안전 원장·공개 세대 검사 후에만 공개 후보 생성. 암호화 스트림 포맷만으로 운영 이미지 저장소의 원자 스냅샷·외부 불변 저장소·영구 KEK/신뢰 anchor·실제 장애 복원·일일/월간 자동화를 증명하지 못했다. **PROPOSED**, 서비스 공개 게이트 보류.

## D-009 필수 CI 이후 명시적 안전 배포·호환 롤백 (PROPOSED)

### 현재 유효한 운영 경계 — 과거 필수조건보다 우선 (2026-12-01)

<!-- ACTIVE_POLICY:D-009 BEGIN -->
- **정상 배포:** `REQUIRED_CI_AND_APPROVAL` — 보호된 `main`의 필수 CI 결과와 승인형 GitHub 배포 경로 사용
- **관리자 직접 Pages Write:** `ACCEPTED_RISK` — 코디갤러리 개인 운영 계정의 소유자/로컬 Wrangler 직접 쓰기 예외를 인지하고 수용
- **관리자 직접 쓰기 기술적 차단:** `NOT_REQUIRED` — 이 예외의 완전한 차단은 SP-10 완료나 P1 공개의 필수 조건이 아님
- **공급자 직접 배포 우회 실험:** `FAIL` — 우회가 실제 가능하다는 증거 보존, 정책 수용을 기술적 PASS로 오인하지 않음
- **다음 검증:** `10-D, 10-C` — 예약 감지·실제 장애 자동 알림을 먼저 실증하고, 안전 원장·운영 호환 롤백을 검증
- **대체(SUPERSEDED) 범위:** 2026-11-30~12-01의 사람/로컬 Pages Write 회수·완전 차단을 필수로 규정한 **과거 조건만** 대체하며, 정상 배포의 CI/승인과 삭제·백업·복구 안전 게이트는 유지
- **재검토 트리거:** 다른 배포 관리자 추가, 계정·토큰 침해 징후, 서비스 운영·권한 경계 변경 등 기존 위험 수용 전제의 변화
<!-- ACTIVE_POLICY:D-009 END -->

아래는 변경 전 판단과 실험 사실을 포함한 **시간순 결정 이력**이다. 현재 필수 작업 판정에는 위 운영 경계를 적용한다.

2026-11-30, G-002/T-003·G-003/T-005. 테스트한 HEAD와 배포 아티팩트가 불일치하거나 CDN 자동 배포가 CI를 우회하면 검증되지 않은 코드·과거에 차단된 작품이 공개될 수 있다.

- **대안:** (A) push마다 공급자 직접 자동 배포(빠르지만 필수 CI와 안전 제거 우회 위험), (B) 검증된 CI 결과의 정확한 커밋·아티팩트 SHA-256을 결속하고 최신 차단 sequence·DB 스키마 호환성과 smoke 확인 후 **별도 승인/활성화**(P0 합성 후보), (C) 배포/이전 경로 모두 항상 점검·전진 수정만 허용(간단하지만 장애 복구 지연 가능). 우선 (B)를 합성 테스트하고, 실제 공급자 보안·rollback 정책은 후속.
- **로컬 근거:** [SP-10 로컬 게이트](../spikes/sp-10/RESULT.md)는 필수 검사 성공/실패/미실행, SHA 부조화, 잠재적 안전 상태 후퇴·차단 URL·HTML 불일치, 스키마 호환 실패를 거절한다. 127.0.0.1 임시 HTTP에서 안전 차단 시 503, 새 세대 200, 이전 배포 경로 404를 확인했다. 전체 SP-03/04/09/10 회귀 **223 PASS/1 SKIP**.
- **채택 전 필수:** 모의 CI 영수증은 누구나 생성할 수 있어 **GitHub 검증된 run ID와 권한/브랜치 보호가 아닐 뿐 아니라, 로컬 포인터는 외부 CDN의 고유 과거 URL을 막지 못한다.** GitHub Actions 워크플로의 실제 실행·권한, 커밋/산출물 SHA 증거, provider 자동 배포 우회 차단, 실제 폐기 가능한 환경의 smoke·안전 상태·스키마 rollback, Django check --deploy/비밀·운영 알림 검증이 완료될 때까지 **PROPOSED**·공개 보류.
- **실제 GitHub CI 후속(2026-11-30):** [run #46432904950](../spikes/sp-10/evidence/github-actions-001/summary.md)에서 HEAD bdcdb03의 읽기 전용 unit/security/safety 회귀 **222 PASS/2 SKIP**, 합성 HTTP 15/15, 선행 테스트 성공 후 후보 생성 작업 success. ZIP을 직접 내려받아 실제 파일 digest와 HEAD 결속을 검증했다. 모의 영수증의 진위 문제는 **별도 GitHub run 조회로 실험 단계에서만 보완**한 것이며 보호 브랜치/운영 배포 게이트와 실제 CDN rollback·장애 알림은 여전히 미충족. D-009 **PROPOSED 유지**.

2026-11-30 후속: [GitHub run #46438842655](../spikes/sp-10/evidence/github-actions-002/summary.md)에서 HEAD `d01a4aa`의 Django 배포 설정 검사·회귀·합성 후보 생성이 모두 success였고 artifact 바이트를 재대조했다. 이어 [전용 Cloudflare Pages 실험](../spikes/sp-10/evidence/cloud-release-001/summary.md)에서 같은 검증 후보를 두 production deployment로 만든 뒤 공급자 UI의 실제 rollback을 실행하고 사후 원격 바이트 **30/30 PASS**를 확인했다. [main 보호 규칙 실증](../spikes/sp-10/evidence/branch-protection-001/summary.md)에서는 `protected=true`와 두 required GitHub Actions check의 `enforcement_level=everyone` 적용을 확인했다. 다만 두 고유 deployment URL은 rollback 뒤에도 직접 접근 가능하고 Pages Write 보유자는 GitHub 밖에서 공급자 rollback을 실행할 수 있다. 따라서 (B)의 방향은 강화됐지만 provider 권한·안전 원장·schema rollback·운영 모니터까지 닫히지 않아 D-009는 **PROPOSED 유지**한다.

2026-11-30 추가: [provider-bypass-001](../spikes/sp-10/evidence/provider-bypass-001/summary.md)에서 위 우려를 실제 재현했다. 보호된 `main`의 기존 SHA를 Cloudflare Source로 넣어도 해당 commit에 없는 로컬 합성 바이트가 production에 배포돼 최종 10/10 원격 일치를 보였다. GitHub 보호만으로 provider 배포를 강제할 수 없으므로 **운영 Pages Write 자격증명은 CI 배포 경로에 한정하고 사람/로컬 일반 쓰기 권한과 분리하는 방향**을 D-009의 필수 조건으로 추가한다. 계정 소유자의 현재 Pages Write 경계는 아직 미완료이므로 D-009는 PROPOSED 유지. 한편 [schema-migration-002](../spikes/sp-10/evidence/schema-migration-002/summary.md)는 합성 PG17 v2↔v3 실제 migration/rollback 및 구버전 앱 rollback 차단을 13/13 PASS해 schema 쪽 기술 가능성은 강화했다.

2026-12-01 후속: [CI 전용 Pages 권한 설계](../spikes/sp-10/CI_PAGES_ACCESS.md)에 따라 GitHub Environment `sp10-pages-probe`에 보호 브랜치·승인자 제한을 실제 적용하고, `main`의 성공한 push CI run/필수 검사/합성 바이트를 확인하는 수동 워크플로를 구현했다. Cloudflare 공식 `Pages Write`는 계정 범위의 생성·수정·삭제를 허용하며 단일 Pages 프로젝트 범위 강제는 확인되지 않았다. 따라서 계정/인간 관리자·기존 Wrangler 쓰기 권한을 조사·회수하기 전에는 공급자 우회 FAIL을 해소하지 못한다. D-009 **PROPOSED 유지**.

2026-12-01 추가(운영 위험 분리): 사용자는 개인 프로젝트의 현 Cloudflare 계정을 재사용하고, 실험 프로젝트는 추후 정리하며, 사람/관리자의 예외적 직접 배포 가능성은 CI의 정상 운영 경로와 분리 관리하는 방향을 선택했다. [Pages 토큰 실증](../spikes/sp-10/evidence/pages-ci-token-001/summary.md)에서 계정 한 개에 대한 `Pages Write` API 토큰을 발급하고 GitHub Environment에만 저장한 후 로컬 Pages 프로젝트 조회를 **PASS**했다. 다만 실제 승인형 GitHub CI 배포는 아직 NOT_RUN이며, Cloudflare 관리자/OAuth의 직접 배포 우회 **FAIL은 해소되지 않았다**. 이 선택은 CI 정상 경로의 실용적인 보안 운영 정책이지 provider 전체의 강제 차단 실증으로 소급 판정하지 않는다. D-009 **PROPOSED 유지**.

2026-12-01 [보호 main 병합·승인형 사전 검증](../spikes/sp-10/evidence/main-ci-deploy-001/summary.md): PR #1 병합 `cd589c2`, 같은 HEAD의 실제 push CI [#46461847934](https://github.com/kjs83036/codygallery/actions/runs/46461847934) 필수 두 작업 성공, 승인형 배포 [#46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236) 사전 검증 성공을 확인했다. 공급자 업로드는 Environment 사용자 승인 대기(`waiting`), 원격 배포/바이트 검증 **NOT_RUN**. CI 정상 흐름의 증거는 강화됐지만 기존 provider 직접 쓰기 우회 **FAIL**과 운영 안전 원장·공개 게이트 미완료로 D-009 **PROPOSED 유지**.

2026-12-01 [실제 승인형 배포](../spikes/sp-10/evidence/pages-ci-deploy-001/summary.md): 보호된 `main` `e3ea6a7`의 두 필수 CI 작업 통과 뒤 사용자 Environment 승인으로 GitHub Actions→Cloudflare Pages 전용 합성 프로젝트 production 배포를 완료하고, canonical·신규 고유 URL의 공개 두 파일 **20/20 SHA-256·본문 바이트 일치 PASS**를 확인했다. 이전 고유 URL은 **18/18 접근 지속**하여 안전 제거 필요성을 재확인했다. 실사용 승인형 배포 경로의 가능성은 확인됐으나 관리자/OAuth Pages Write 우회 **FAIL**, 안전 원장·차단 URL·실제 제품 DB/백업·운영 알림 등 미검증이 남아 있어 D-009 **PROPOSED 유지**.

2026-12-01 [사용자 기존 합의 재확인 — 관리자 직접 배포 위험 수용]: 2026-11-30 사용자는 **본인이 관리하는 코디갤러리 전용 Cloudflare 계정**을 사용하고 실험 프로젝트는 추후 정리하며, 관리자가 직접 Wrangler로 배포할 수 있는 능력은 **개인 운영에서 수용할 위험**으로 판단했다. 정상적인 변경·배포에는 GitHub 필수 CI 및 승인형 배포 경로를 적용하지만, **계정 소유자/로컬 Wrangler Pages Write 권한을 기술적으로 완전히 차단하는 것은 필수 작업이나 P1 공개 차단 조건으로 삼지 않는다.** 과거 [우회 실증](../spikes/sp-10/evidence/provider-bypass-001/summary.md)의 FAIL 사실은 지우거나 PASS로 바꾸지 않는다. 이는 운영자가 정책을 따르고 자격증명이 보호된다는 전제의 **위험 수용**으로, 제3자 자격증명 탈취까지 불가능함을 증명하는 것은 아니다. D-009 전체는 안전 원장·과거 URL 제거·운영 롤백·장애 알림 등의 미검증으로 **PROPOSED 유지**한다. 이전 11/30~12/01 문장의 '사람/로컬 Pages Write 차단이 필수'라는 조건은 이 사용자 합의로 **대체**하며 별도 최우선 작업으로 재상정하지 않는다.

2026-12-01 추가 [현재 사용자 지정 우선순위]: 이번 작업 순서를 **10-D 예약 감지·Discord 실제 장애 알림 → 10-C 안전 롤백·SP-09 기록 → SP-04 무과금 이미지/긴급 삭제 → SP-05 실제 인증/E2E**로 갱신한다. 기존 10-C 선행 우선순위는 **SUPERSEDED(순서만 대체)**하며 10-C 자체의 완료 기준·과거 실험 사실은 변경하지 않는다. 현재 격리 10-D 실제 HTTP 장애/복구 Discord ACK [#46664877307](https://github.com/kjs83036/codygallery/actions/runs/46664877307) PASS와 10-C PG17 재검증 26/26 PASS는 각각 제품 운영 실증이 아니므로 D-009 **PROPOSED 유지**.

2026-12-02 운영 후보 추가: GitHub 자체 `schedule` 발화가 아직 관측되지 않아 [SP-10 Windows 백업 예약](../spikes/sp-10/evidence/host-dispatch-001/summary.md)을 추가했다. 기존 개인 Windows PC가 30분마다 무료 공개 저장소의 감시 워크플로를 **`workflow_dispatch`**로 호출하며 Secret은 GitHub에만 둔다. [실제 자동 예약 GitHub #46674937225](https://github.com/kjs83036/codygallery/actions/runs/46674937225)의 성공·정확한 합성 HTTPS 200/200과 상태 복원 PASS가 근거다. 이 방식은 PC 전원/키링·네트워크에 의존하고 GitHub 자체 `schedule` 관측을 대체하지 않으므로 장애 감지 운영 SLA 및 독립 영구 원장은 미실증; D-009 **PROPOSED**와 관리자의 `ACCEPTED_RISK`는 변경하지 않는다.

## D-010 비공개 이미지용 무과금 저장소와 안전 삭제 경로 (PROPOSED)

2026-12-01, G-002/T-003·G-003/T-005, D-002 무과금 절대 조건과 D-005~006 데이터/안전 원장 계약에 연계. Cloudflare R2 계정은 구독 비활성이고 활성화 시 자동 청구 위험이 있어 신규 자원 생성은 BLOCKED_ACCOUNT_SUBSCRIPTION. 학생 이미지가 과거 Pages 정적 배포에 포함되면 고유 URL이 삭제 전까지 남을 수 있으므로 저장소를 분리하고 공개 경로에서 **현재 DO 안전 세대를 확인한 후에만 매개 응답**한다.

- **대안 비교:** (A) R2(현 계정 구독·과금 경계 위반), (B) Workers KV Free(무료 저장 1GB, 읽기 10만/일·쓰기 1천/일의 실패형 한도; 전역 캐시 stale 읽기는 60초 이상 가능), (C) D1 Free BLOB 또는 DO SQLite(스키마·쓰기/읽기 한도와 장애 결속 재검증 필요), (D) Pages 정적 Assets(과거 고유 URL 우회 위험). 이중 **(B)를 우선 무료 실증 후보**로 검토하되 최종 운영 저장소 채택은 보류한다. [KV 공식 한도](https://developers.cloudflare.com/kv/platform/limits/) · [초과 오류](https://developers.cloudflare.com/kv/platform/pricing/) · [전역 일관성](https://developers.cloudflare.com/kv/concepts/how-kv-works/).
- **구현 근거:** [SP-04 kv-free-adapter-001](../spikes/sp-04/RESULT.md) [PR #41](https://github.com/kjs83036/codygallery/pull/41)에서 기존 R2 읽기 인터페이스와 호환되는 KV 어댑터를 구현했다. 1MiB WebP SHA-256·카탈로그 세대·DO 안전 상태 전후 검사, 삭제 404·오류 503을 포함하여 Worker Node **23 PASS**, 안전 shell **14 PASS**. 실제 KV namespace 바인딩·원격 쓰기/삭제·동시 t0 다지역 응답은 NOT_RUN.
- **공개 게이트:** 이미지와 카탈로그의 쓰기·삭제에 앞서 DO 단조 세대를 높이고, 구세대 KV/오래된 Pages 고유 URL을 재노출하지 않도록 안전 확인과 공급자 삭제 범위를 검증해야 한다. **KV 같은 키에서 오래된 응답이 가능하므로 저장소의 읽기/쓰기만으로 삭제 60초를 보장하지 않는다.** 기존 Pages 최초 전체 제거 확인 t0+80.469초는 제안 60초 **FAIL**, 그 시각이 실제 노출 종료 시각이라는 의미는 아니다. [원시 검증](../spikes/sp-04/evidence/cdn-gated-removal-003/summary.md).
- **채택 전 조건:** 현재 계정에서 카드·유료 구독·초과 자동 청구 없이 KV Free를 사용할 수 있는지 실제 읽기 전용 계정/요금 확인, 쓰기와 DO 안전 세대 선행 갱신의 원자 실패 처리, 불변 이미지 키·유효 SHA, 일별/총 용량 상한 실패 동작, 같은 t0의 독립 PoP·브라우저·기존 Pages 고유 URL 60초, SP-09 독립 영구 신뢰 하한·백업을 검증한다. 하나라도 미충족이면 미디어 발행을 차단한다. **PROPOSED**; 기존 D-002는 그대로 **ACCEPTED**.

2026-12-02 [KV 안전 변이 구현·독립 검토](../spikes/sp-04/gate-worker/evidence/kv-mutation-local-001/summary.md): [PR #47](https://github.com/kjs83036/codygallery/pull/47)에서 DO blocked+pending 예약→세대별 불변 KV 게시→DO 최종 공개·카탈로그 SHA 결속을 구현했다. 독립 QA가 재현한 기존 manifest 누락 삭제 실패/대기 중 공개/같은 세대 KV 재삽입의 3개 결함을 차단하고 로컬 Node 39 PASS·safe-shell 14 PASS. 진행 중 긴급 `202`는 공개 차단만 의미하고 물리 객체 삭제를 의미하지 않는다. **실제 Cloudflare 계정 KV Free 바인딩·원격 DO 런타임·카드/과금·전역 60초/이전 Pages 고유 URL/물리 삭제는 NOT_RUN**, 기존 80.469초/60초 FAIL 그대로. D-010 **PROPOSED** 유지.

## D-011 개발 PC 운영 의존성 금지 (ACCEPTED)

2026-12-02, G-002/T-003(SP-10)·G-003/T-005~006. 사용자는 **현재 Windows 개발 PC는 추후 코디갤러리 운영에 사용하지 않는다**고 확정했다. AWS 임시 운영 이후의 로컬 이전 대상은 **별도 보유 컴퓨터**이며, 개발 PC의 Docker·Tailscale·작업 스케줄러 실험은 이전 대상 장비의 운영 적격성이나 실서비스 감시의 근거가 아니다.

- **대안:** (A) 개발 PC Windows 상시 예약에 의존(PC 전원·로그온·키링 종속으로 거부), (B) GitHub Actions 등 개발 PC와 독립된 무료 외부 감시(현 `schedule` **NOT_OBSERVED**, 실행/신뢰 원장/비용 검증 전까지 운영 완료로 미판정), (C) 향후 별도 운영 서버에서 작업 실행(이전 장비·네트워크 검증 전까지 보류). 독립 외부 감시를 우선 검증하고, 실험이 막히면 `BLOCKED`로 둔다. 개발 PC에 상시 우회 구현을 설치하지 않는다.
- **효력:** 현재 개발 PC는 일회용 합성 검증만 허용하며 서비스 감시·알림·백업·발행의 운영 예약, 로컬 인증·로그온·전원에 따른 상시 실행의 의존 대상에서 **제외**한다. 새 상시 실행 호스트/스케줄러 도입 시 실제 운영 대상과 일치하는지 먼저 확인한다. 실험용 Windows 예약은 일회성 고유 작업명·종료 시 해제하는 경우에만 허용한다.
- **철거·증거:** 과거 [Windows 합성 예약 실측](../spikes/sp-10/evidence/ops-host-scheduled-006/summary.md)과 [GitHub 호출 실측](../spikes/sp-10/evidence/host-dispatch-001/summary.md)은 역사적 PASS로 보존하지만 운영 후보로는 **SUPERSEDED**한다. 2026-12-02 `Codygallery-SP10-ReadOnly-Monitor`, `Codygallery-SP10-GitHub-Discord-Dispatch` 두 개를 실제 Windows 작업 스케줄러에서 등록 해제하고 재조회 시 모두 미등록 확인. 과거 등록 스크립트는 `-Remove` 전용으로 변경하고 [필수 CI 회귀](../spikes/sp-10/tests/test_development_host_boundary.py)로 비일회성 등록 경로를 차단한다.
- **변경 범위:** D-009의 정상 배포 CI·승인 및 관리자 `ACCEPTED_RISK`, D-002 무과금, SP-10 실제 장애/복구 알림·독립 영구 원장의 미완료 조건은 그대로 유지한다. GitHub 자체 `schedule`은 미관측 상태이며 개발 PC 우회 성공을 운영 감시 완료로 인정하지 않는다.
- **재검토 트리거:** 사용자가 운영 대상 장비를 명시적으로 변경하거나, 개발 PC와 무관한 외부 감시/전용 서버의 실제 일정·알림·비용·권한이 증명될 때 운영 후보를 다시 평가한다.

## D-012 서버 측 무료 장애 감시 후보와 계정 요금 경계 (PROPOSED)

2026-12-02, G-002/T-003, SP-10 10-D. GitHub `schedule`은 워크플로 활성·기본 브랜치·액션 권한과 cron 변경까지 확인했으나 09:46 KST 전체 `event=schedule` **0회**이고, 수동 dispatch 성공만 존재한다. D-011에 따라 현재 개발 PC 예약으로 우회할 수 없다.

- **대안:** (A) GitHub `schedule` 단독(현재 발화 미실증·실행 누락 위험), (B) [Cloudflare Workers Free Cron과 SQLite Durable Object](../spikes/sp-10/cron-worker/README.md)(개발 PC와 독립, 비공개 합성 HTTPS 조회·영속 상태·디스코드 중복 억제 후보), (C) 향후 별도 보유 운영 서버 작업(장비·실제 이전 미완료). (B)는 **격리 후보 코드·로컬 검증까지만 진행**하며 운영 채택·원격 배포는 보류한다.
- **근거·한계:** [Cloudflare Workers Free 제한](https://developers.cloudflare.com/workers/platform/limits/)은 Cron 5개/계정·CPU 10ms/예약, [SQLite DO 무료 제한](https://developers.cloudflare.com/durable-objects/platform/pricing/)은 일일 작업 및 저장 용량을 제한한다. 합성 30분 Cron은 하루 48회, 2회 조회 최대 96회로 계산되지만 **현재 실제 계정의 무료 요금제·이미 점유된 Cron 수·자동 유료 전환 차단·실제 CPU와 저장소 잔량이 확인되지 않아 무과금을 보장할 수 없다.** D-002 무료 결제 0과 D-011 개발 PC 비운영 경계를 우선한다.
- **증거:** [격리 Node 15 PASS·Wrangler dry-run·로컬 scheduled 시뮬레이션](../spikes/sp-10/evidence/cron-free-local-20261202/summary.md). 기존 합성 Pages URL·SHA만 점검하며 과거 GitHub Secret은 복제하지 않는다. Discord ACK가 확정되지 않으면 자동 재전송 대신 `pending`으로 차단하는 안전 우선 설계지만 수동 복구·실전 중복/누락 기준은 **미완료**.
- **채택 전 차단 조건:** 계정 현재 Workers Free·Cron 사용량과 과금 경계·비밀값 관리 경로, 새 Worker 전용 서비스 ID, 실제 무료 CPU/원격 DO 연속성, 예약 두 회 이상 자동 발화, 장애/복구 Discord 자동 ACK와 중복 억제, pending 안전 재개를 검증한다. 만족하기 전에는 **PROPOSED**, 공개 또는 운영 감시 완료로 판정하지 않는다. GitHub 자체 `schedule` **NOT_OBSERVED**는 기록 그대로 유지.

2026-12-02 [실제 로그인 계정 Free 조회](../spikes/sp-10/evidence/cloudflare-free-account-20261202/summary.md): Workers 요금제 **Free/US$0 현재 적용**, Worker 1개, 기존 Cron **0/5** 확인. GitHub 저장소 `DISCORD_WEBHOOK_URL` 및 기존 보호 환경 `sp10-pages-probe`의 Cloudflare token/account secret **이름만 존재 확인**. [수동 승인형 배포 워크플로](../.github/workflows/sp10-cron-free-deploy.yml)를 준비해 보호 `main`·필수 CI·환경 reviewer/branch policy를 그대로 적용한다. 해당 토큰의 Workers 쓰기 범위 및 실제 Cloudflare 예약/CPU·DO·Discord 실증은 여전히 **NOT_RUN**. 무료 계정 확인은 완료했지만 D-012는 원격 검증 완료 전까지 **PROPOSED**.

2026-12-02 [사용자 Environment 승인 후 무료 격리 Worker 실제 배포](../spikes/sp-10/evidence/cron-free-remote-deploy-20261202/summary.md): 기존 D-012의 **"격리 후보 로컬 검증까지만 진행·원격 배포 보류"는 사용자 승인된 합성 원격 배포 범위에 한해 `SUPERSEDED`**. 기존 Pages Write 토큰의 Workers 권한 부족으로 첫 실행이 실패했으나, 별도 Workers 토큰을 보호 Environment Secret으로 분리하고 [#46790679341](https://github.com/kjs83036/codygallery/actions/runs/46790679341)을 실행해 **두 job PASS**. Cloudflare 비공개 Worker·Cron 트리거 1개·DO 바인딩 1개·Secret 이름 확인. **실제 자동 예약 두 회 이상·DO 영속 상태·CPU/오류/Free 사용량·Discord 장애/복구 ACK·pending 복구 미검증**이므로 **운영 감시 채택 보류 및 D-012 `PROPOSED`는 계속 유효**. D-002 무과금·D-011 개발 PC 비운영·D-009 필수 CI/Environment 승인 유지.

2026-12-02 [자연 발화 후 원격 실측](../spikes/sp-10/evidence/cron-free-automatic-20261202/summary.md): 위 배포 시점의 `NOT_OBSERVED` 이후 같은 Worker에서 **호출 3회·합성 HTTPS 2xx 6회·DO HTTP 3회/저장소 읽기 2·쓰기 3**을 Cloudflare 계정 UI로 확인했다. Worker CPU 표시 **2ms**, Worker/DO 오류 **각 0**, 요금제는 Free 유지. **Cron 발화·실제 DO 저장소 접근은 PASS**, 반면 원장 값의 직접 조회·재시작 복원·Discord 장애/복구 ACK 및 pending 원격 재개, 전체 서비스 감시/비용 장기 실증은 별도 `NOT_RUN`이다. `pending` 수동 확인 후 복구 후보는 Node 19/19·Wrangler dry-run PASS이며 **원격 미배포/안전한 내부 관리 호출자 미구현**. D-012 **PROPOSED**, 운영 채택 보류와 D-011 개발 PC 금지·D-002 무과금은 그대로다.

2026-12-05 [비공개 관리 RPC 로컬 검증](../spikes/sp-10/evidence/monitor-admin-local-20261205/summary.md): 공개 HTTP 관리 경로 대신 기존 Worker의 named service RPC와 별도 관리 Secret을 선택한다. 고정 DO 읽기/기존 pending 검토만 허용하고 ACK 처리 중 경합을 차단한다. 기존 승인형 배포 환경에서 별도 Secret 주입만 준비했다. 개별 운영자 신원 결속과 승인된 실제 호출자 결선은 원격 검증 전제다. Node 22 PASS·로컬 SQLite DO/실제 scheduled 통합 1 PASS·Python 24 PASS·dry-run PASS. 원격 미배포/실전 ACK·비용·상태 지속 검증 NOT_RUN; D-012 PROPOSED 및 D-002/009/011 경계 유지.

2026-12-06 [10-D 격리 1인 승인 예외](../spikes/sp-10/evidence/isolated-solo-policy-20261206/summary.md): 사용자 승인에 따라 `sp10-cron-isolated-test`에 한해 이전 격리 경로의 독립 승인자/자기 승인 금지 조건을 SUPERSEDED한다. `kjs83036` 필수 수동 승인, 관리자 우회 금지, 정확한 테스트 브랜치, 승인 기록 및 SHA 결속, 관리 호출자 신원 검증을 유지한다. 1인 승인은 독립 검토가 아니며 이 예외는 기존 main/운영 환경에 적용하지 않는다. 실제 GET으로 정책 및 Secrets 0 확인; 실제 배포는 자격증명 격리·Free·신원/승인 검증기 미확인으로 차단한다. D-012 PROPOSED 유지.
