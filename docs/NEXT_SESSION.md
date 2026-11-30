# 다음 세션 인계 — 코디갤러리
- 기준: 2026-11-30 KST. 시작 시 `AGENTS.md`와 `git status --short --branch`, `git rev-parse HEAD`, 최근 로그를 확인한다.
- 브랜치 스냅샷: `feat/sp-01-cloud-spike`. SP-02/03 outbox 통합 기준 커밋 `48dde2d`; 이후 HEAD는 실제 Git에서 조회한다.
- 목표: `G-002/T-002~004` 및 `G-003/T-005` **IN_PROGRESS**, `T-001` DONE, `T-006` PLANNED. `D-003` AWS→로컬 경로 ACCEPTED, `D-004` 무도메인 HTTPS 후보 PROPOSED.

## 확인된 증거
- [SP-01](../spikes/sp-01/RESULT.md): Pages 정적 브라우저 240/240·AWS 합성 SSH 터널 90/90·Tailscale Funnel HTTPS/TLS/재시작/공개 해제 9/9 PASS. Render 자연 cold p95 **12.704초**, 01-C 제안 10초 **FAIL** 유지.
- [funnel-https-004](../spikes/sp-01/evidence/funnel-https-004/summary.md): 개발 PC 자체의 공개 HTTPS·403/404/405 및 해제 후 접근 차단 PASS. 실제 독립 외부망, 별도 이전 장치, node FQDN/OAuth redirect URI 연속성 NOT_RUN.
- [SP-02](../spikes/sp-02/RESULT.md): 격리 PG17 동시 등록/업데이트 20개·outbox 원자성 8/8 PASS. [SP-03 outbox 연계](../spikes/sp-03/RESULT.md)로 단일 코디네이터 임대·재선점·재시도·HTTP ACK까지 28/28 부분 PASS. 실제 스케줄러·실환경 휴면 NOT_RUN.
- [SP-03](../spikes/sp-03/RESULT.md): 최신 `outbox-local-007` `python -O` 통합 28/28 PASS, 별도 Python 2개 프로세스의 공유 로컬 디렉터리 발행 경합 등 회귀 26/26 PASS. 실제 CDN·복수 호스트 CAS 및 배포 지연/표본 NOT_RUN.
- [SP-04](../spikes/sp-04/RESULT.md): 로컬 안전 차단/HTTP 경합 11/11, CDN 검사기 단위/회귀 26/26 PASS. 기존 Pages 과거 고유 배포 URL 두 개에서 갤러리 **각 5/5 HTTP 200**·전체 조회 **30/30 HTTP 200**; 이전 이미지 URL은 200 HTML fallback. Cloudflare 새 격리 프로젝트의 실제 삭제·CDN 캐시 실증은 **BLOCKED_AUTH / NOT_RUN**. [원시 증거](../spikes/sp-04/evidence/remote-history-002/summary.md), [실행 경계](../spikes/sp-04/CDN_RUNBOOK.md).
- [SP-05](../spikes/sp-05/RESULT.md): 합성 OAuth state/Host, Origin·CSRF·쿠키·30분 유휴 경계 15/15 PASS. 실제 Discord 앱/서버 가입·브라우저 E2E NOT_RUN.
- [SP-06](../spikes/sp-06/RESULT.md): 외부 통신 없는 URL 구문/비교키 46/46 PASS, 실제 DNS·redirect·DB 등록 연계 NOT_RUN.
- [SP-07](../spikes/sp-07/RESULT.md): 별도 Docker internal 네트워크 자체 public/canary 19/19 PASS, 생성 컨테이너/네트워크 정리. 실제 공인 egress·클라우드 경계 07-F NOT_RUN.
- AWS: [aws-005](../spikes/sp-01/evidence/aws-005/summary.md)/[aws-006](../spikes/sp-01/evidence/aws-006/summary.md) — 서울 EC2 1대·암호화 gp3, 월 예상 결제 USD 0.00, 예산 경보 정상. Free Plan 2027-02-25 19:22 KST 종료, **2027-02-11 이전 완료 목표**. 월말 확정 청구/크레딧 변동 NOT_RUN.

## 다음 3개 행동
1. SP-04: Cloudflare Wrangler 인증(`whoami` NOT_CONNECTED)·무료 계정 소유권 승인 후 **별도 `codygallery-sp04-*` 프로젝트만** 생성·v1/preview→v2→기존 배포 삭제→전체 URL 5회 이상 검증. **기존 `codygallery-sp01` 불변**. 준비된 [fixture·검사기](../spikes/sp-04/CDN_RUNBOOK.md)로 계속 진행. 실제 제거 완료까지 서비스 공개 금지.
2. SP-05/06/07: 승인된 테스트 Discord 앱·서버 및 독립 네트워크·소유 fixture를 확보하면 실제 OAuth/가입·브라우저·DNS/redirect·인터넷 egress 제한을 시험. 그전에는 합성 결과만 부분 PASS.
3. T-005: 실제 이전 예정 보유 PC의 CPU/RAM/디스크/전원/UPS/WAN·CGNAT와 외부 HTTPS/FQDN 전환·백업·단일 writer 리허설. AWS 최종 결산은 무료 Bills UI에서만 확인.

## 차단·금지 경계
- 기존 Neon `codygallery` 용도 미확정으로 강제 장애·데이터/스키마 변경 금지. 실제 학생 데이터·Discord 토큰/개인 비밀·운영 제품 URL을 실험에 사용하지 않는다.
- 과거 Cloudflare 배포·현재 AWS EC2 1대는 보존. 중복 EC2·유료 자원·카드 등록·플랜 전환 금지. Cost Explorer 유료 API 재호출 금지.
- Tailscale Funnel/Serve 공개 설정은 **둘 다 `{}`** 확인. Tailnet 정책의 `autogroup:member` Funnel 권한 및 HTTPS Certificates는 계정에 유지; 무단 변경 금지. Chrome CoS 탭 보호, 일반 브라우징 Edge.
- 실제 서비스 공개·삭제/차단·DB 이전·P1 승인은 SP-04/05/07/09/10 및 기획 정책 게이트 전 **BLOCKED**. `docs/PROJECT_MAP.md`·`DECISIONS.md`와 각 `spikes/sp-*/RESULT.md` 원본이 상태의 기준.
