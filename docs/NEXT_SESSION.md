# 다음 세션 인계 — 코디갤러리
- 기준: 2026-11-30 KST. 시작 시 `AGENTS.md`와 `git status --short --branch`, `git rev-parse HEAD`, 최근 로그를 확인한다.
- 브랜치 스냅샷: feat/sp-01-cloud-spike. 이번 절대 URL 리다이렉트 실험 착수 전 확인된 커밋 a2ceca0; 이후 HEAD는 실제 Git에서 조회한다.
- 목표: `G-002/T-002~004` 및 `G-003/T-005` **IN_PROGRESS**, `T-001` DONE, `T-006` PLANNED. `D-003` AWS→로컬 경로 ACCEPTED, `D-004` 무도메인 HTTPS 후보 PROPOSED.

## 확인된 증거
- [SP-07 실제 절대 HTTPS redirect](../spikes/sp-07/evidence/absolute-local-001/summary.md): 별도 소유 Cloudflare preview 실제 302 Location → 기존 V2 HTTPS 정상 2 hop·SHA 일치, 두 번째 목적지의 통제된 사설 DNS 주소는 재검증에서 연결 전 차단. Docker canary 비허용 GET 0, **12/12 PASS**. 이번 preview만 삭제한 뒤 별칭/고유 URL 404, 기존 V2 200/SHA 동일. AWS 기존 앱 read-only healthz 200, 추가 자원 없음.
- [SP-07 IPv4/IPv6·합성 DB 로컬 내부망](../spikes/sp-07/evidence/ipv6-internal-003/summary.md): Docker Desktop 별도 internal/IPv6 브리지 2개, HTTP IPv4·IPv6와 합성 TCP 5432 양성 대조 3건 및 다른 내부망의 직접 TCP 9건 전부 거부. **003 최종 26/26 PASS**, canary HTTP 정상 GET 2·합성 DB 정상 연결 1 외 비허용 수신 0, 임시 리소스 0. 이전 001 20/20·002 25/25 결과 보존. AWS는 기존 앱/네트워크를 읽기 전용 확인하고 healthz 200; 운영 네트워크 변경 없음.
- [SP-07 제어 DNS 재바인딩·취소](../spikes/sp-07/evidence/aws-rebind-001/summary.md): 기존 서울 EC2 자체 UDP DNS의 **공인→사설 답변 변경**을 실제 소유 HTTPS 302 후 재조회해 **26/26 PASS**. canary 비허용 GET 0, 자체 작업 강제 종료 시 컨테이너/PID 소멸, 기존 앱 healthz 200. 실험용 Cloudflare preview 삭제 뒤 별칭·고유 URL 404, 기존 V2 200/SHA 일치. [로컬 Linux 시간·본문·동시성](../spikes/sp-07/evidence/limits-local-002/summary.md) 최종 **10/10 PASS**. **AWS 동일 제한 실행은 도구 보안 통제로 BLOCKED**이며 원격 임시 소스 정리됨.
- [SP-07 AWS 최신](../spikes/sp-07/evidence/aws-07f-010/summary.md): 초기 008의 23/23 호스트 IP 사전 고정 후 [VPC DNS 53만 허용한 10/10 진단](../spikes/sp-07/evidence/aws-dns-002/summary.md)으로 검사 컨테이너 직접 DNS 복구. AWS 009 **25/25**, 안전한 실제 302/loop/과대 응답 AWS 010 **28/28 부분 PASS**. 이번 preview만 삭제해 별칭/고유 URL 404, production V2 200/SHA 동일. 기존 Django healthz 200·임시 서버/Docker 정리.
- [SP-01](../spikes/sp-01/RESULT.md): Pages 정적 브라우저 240/240·AWS 합성 SSH 터널 90/90·Tailscale Funnel HTTPS/TLS/재시작/공개 해제 9/9 PASS. Render 자연 cold p95 **12.704초**, 01-C 제안 10초 **FAIL** 유지.
- [funnel-https-004](../spikes/sp-01/evidence/funnel-https-004/summary.md): 개발 PC 자체의 공개 HTTPS·403/404/405 및 해제 후 접근 차단 PASS. 실제 독립 외부망, 별도 이전 장치, node FQDN/OAuth redirect URI 연속성 NOT_RUN.
- [SP-02](../spikes/sp-02/RESULT.md): 격리 PG17 동시 등록/업데이트 20개·outbox 원자성 8/8 PASS. [SP-03 outbox 연계](../spikes/sp-03/RESULT.md)로 단일 코디네이터 임대·재선점·재시도·HTTP ACK까지 28/28 부분 PASS. 실제 스케줄러·실환경 휴면 NOT_RUN.
- [SP-03](../spikes/sp-03/RESULT.md): 최신 `outbox-local-007` `python -O` 통합 28/28 PASS, 별도 Python 2개 프로세스의 공유 로컬 디렉터리 발행 경합 등 회귀 26/26 PASS. 실제 CDN·복수 호스트 CAS 및 배포 지연/표본 NOT_RUN.
- [SP-04](../spikes/sp-04/RESULT.md): 로컬 안전 차단/경합 11/11, CDN 검사기 회귀 28/28 PASS. 기존 Pages 과거 URL 30/30 HTTP 200 및 이미지 200 HTML fallback 위험 확인. Wrangler 인증 후 **새 `codygallery-sp04-20261130a` 격리 프로젝트 V1 60/60, V2 상태 80/80, 구배포+preview 삭제 80/80, 강화 재확인 80/80, Edge 새 컨텍스트/재방문 40/40 PASS**. 응답 fixture SHA 140/140 일치; 첫 TLS 실패 20/60 기록. [실환경 원시 증거](../spikes/sp-04/evidence/cdn-live-001/summary.md). 독립 PoP 캐시 hit/miss·정확한 삭제 60초·원격 경합·정책은 NOT_RUN.
- [SP-05](../spikes/sp-05/RESULT.md): 합성 Django 15/15 및 [로컬 TLS·Edge 브라우저](../spikes/sp-05/evidence/browser-https-002/summary.md) OAuth state/Origin·CSRF·세션/30분 유휴·로그아웃 **18/18 PASS**. 테스트 인증서는 자체 서명·일회용. 실제 Discord 앱/서버 가입·Funnel 콜백 NOT_RUN.
- [SP-06](../spikes/sp-06/RESULT.md): URL 구문/비교키 46/46, [일회용 PG17 동시 등록·차단·정규화 충돌](../spikes/sp-06/evidence/isolated-registration-001/summary.md) **12/12 PASS**, 자원 정리. 실제 DNS·redirect·운영 DB/API 연계 NOT_RUN.
- [SP-07](../spikes/sp-07/RESULT.md): 로컬 internal canary 19/19, 소유 Pages HTTPS/canary 9/9, IP 경계 회귀 44/44에서 이번 DNS 회귀 5건 추가, AWS 직접 DNS·안전 redirect [28/28 부분 PASS](../spikes/sp-07/evidence/aws-07f-010/summary.md), [제어 DNS rebind·취소 26/26 부분 PASS](../spikes/sp-07/evidence/aws-rebind-001/summary.md). 실제 공인 권한 DNS/타 VPC/metadata·전체 07-F와 프로덕션 연계는 NOT_RUN.
- AWS: [aws-005](../spikes/sp-01/evidence/aws-005/summary.md)/[aws-006](../spikes/sp-01/evidence/aws-006/summary.md) — 서울 EC2 1대·암호화 gp3, 월 예상 결제 USD 0.00, 예산 경보 정상. Free Plan 2027-02-25 19:22 KST 종료, **2027-02-11 이전 완료 목표**. 월말 확정 청구/크레딧 변동 NOT_RUN.

## 다음 3개 행동
1. SP-07 07-B/C/D/E/F·06-D: [AWS 제어 DNS 재바인딩 26/26](../spikes/sp-07/evidence/aws-rebind-001/summary.md), [로컬 IPv4/IPv6·합성 DB 26/26](../spikes/sp-07/evidence/ipv6-internal-003/summary.md), [실제 절대 HTTPS 302 + 합성 사설 DNS 목적지 12/12](../spikes/sp-07/evidence/absolute-local-001/summary.md) 이후에도 **공인 권한 DNS A/AAAA·캐시, 사설 주소 리터럴을 직접 보내는 실제 HTTP redirect, 다른 AWS VPC/metadata/IPv6 방화벽, 운영 권한·DB 통합** 미완료. [Linux 10초/1MiB/동시성 10/10](../spikes/sp-07/evidence/limits-local-002/summary.md)의 **AWS 동일 실행은 도구 보안 통제로 BLOCKED**이며 우회 금지. 운영 URL 검사 공개 금지.
2. SP-05: 소유권이 확인된 Discord 테스트 앱·서버·가입/비가입 계정을 확보하면 실제 OAuth/가입·탈퇴/장애 및 콜백/Funnel을 검증. 미확보면 **BLOCKED_TEST_APP**이며 운영 계정/학생 데이터/실제 비밀 사용 금지. SP-04는 [cdn-live-001](../spikes/sp-04/evidence/cdn-live-001/summary.md)의 타 PoP·정확한 제거 시간·경합/정책 후속.
3. T-005: 실제 이전 예정 보유 PC의 CPU/RAM/디스크/전원/UPS/WAN·CGNAT·HTTPS/FQDN·백업/단일 writer 리허설. AWS 최종 비용은 무료 Bills UI로 검증. **기존 `codygallery-sp01`과 실험 V2 보존**.

## 차단·금지 경계
- 기존 Neon `codygallery` 용도 미확정으로 강제 장애·데이터/스키마 변경 금지. 실제 학생 데이터·Discord 토큰/개인 비밀·운영 제품 URL을 실험에 사용하지 않는다.
- 기존 Cloudflare `codygallery-sp01` 배포와 실험용 `codygallery-sp04-20261130a`의 안전한 V2, 현재 AWS EC2 1대는 보존. 중복 EC2·유료 자원·카드 등록·플랜 전환 금지. Cost Explorer 유료 API 재호출 금지.
- Tailscale Funnel/Serve 공개 설정은 **둘 다 `{}`** 확인. Tailnet 정책의 `autogroup:member` Funnel 권한 및 HTTPS Certificates는 계정에 유지; 무단 변경 금지. Chrome CoS 탭 보호, 일반 브라우징 Edge.
- 실제 서비스 공개·삭제/차단·DB 이전·P1 승인은 SP-04/05/07/09/10 및 기획 정책 게이트 전 **BLOCKED**. `docs/PROJECT_MAP.md`·`DECISIONS.md`와 각 `spikes/sp-*/RESULT.md` 원본이 상태의 기준.
