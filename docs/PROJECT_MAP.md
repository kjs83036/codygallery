# 프로젝트 목표 지도
```mermaid
flowchart TD
 G001[안전하고 빠른 작품 갤러리] --> G002[P0 기술 검증]
 G002 --> T001[P0-00 실험 준비]
 G002 --> T002[SP-01 무료 호스팅과 성능]
 G002 --> T003[SP-02~12 후속 검증]
 G002 --> T004[AWS EC2 후보 검증]
 G001 --> G003[AWS에서 로컬로 안전 이전]
 G003 --> T005[로컬 이전 준비와 리허설]
 G003 --> T006[실제 전환과 AWS 정리]
```
| ID | 상태 | 완료 조건 |
|---|---|---|
| G-001 | PLANNED | 요구사항 및 공개 게이트 충족 |
| G-002 | IN_PROGRESS | P0 필수 증거 확보 |
| T-001 | DONE | 환경, 기준, 저장소 및 로컬 재현 도구 확보; [증거](../spikes/sp-01/RESULT.md) |
| T-002 | IN_PROGRESS | 로컬 및 cloud-001 정적 브라우저 240/240, API 60/60, 링크 클릭 2/2, Render Suspend 중 정적 링크 10/10 PASS. cloud-003~013의 시계 상관을 포함해 Render 자연 cold **10/10**을 정식 인정했고 nearest-rank p95 **12.704초**로 01-C 제안 기준 10초는 FAIL. 시작 UTC 없는 12.44초 후보와 cloud-007 marker 오류 실행은 제외. Neon scale-to-zero **5/5** 반복에서 총 응답 p50 3.22초, p95 3.26초를 확인했고 과거 Pages 고유 URL 접근 지속도 확인. 별도 Neon의 실제 세션 단절·재연결과 자연 유휴 복귀는 aws-004에서 부분 PASS; DB 전체 장애·내구성 및 01-E 잔여는 SP-01, Discord는 SP-05, 안전 제거는 SP-04에서 계속 검증. [증거](../spikes/sp-01/RESULT.md) |
| T-003 | IN_PROGRESS | SP-02 격리 PG17 원자성 **8/8**, SP-03 로컬 PG17 outbox→HTTP 발행·선점·재시도·ACK **28/28**, SP-03/04 로컬 발행·안전 회귀 **26/26**. SP-04 별도 Cloudflare 격리 프로젝트 V1 60/60, V2 80/80, 이전 배포·preview 제거 후 80/80, 강화 80/80, Edge 40/40 PASS. 초기 TLS 실패·CDN 전체 cache hit/miss·삭제 max 60초 미검증은 보존. **SP-05 합성 Django 15/15와 로컬 HTTPS/Edge 18/18**, **SP-06 오프라인 정규화 46/46과 격리 PG17 06-E/F 12/12**, **SP-07 자체 internal canary 19/19과 소유 Cloudflare HTTPS/격리 canary 로컬 9/9 PASS**. **AWS 07-F 직접 DNS·안전 redirect 28/28과 제어 DNS 재바인딩·취소 26/26 부분 PASS, 로컬 Linux 10초/1MiB/동시 2건 10/10 및 별도 IPv4/IPv6·합성 DB 내부망 26/26, 실제 절대 HTTPS 302·통제된 사설 DNS 목적지 12/12 PASS. AWS 동일 제한은 BLOCKED. **SP-09 청크 암호화 PG17 복원 2회 각 13/13, 복구키 교체 19/19, Docker 역할 분리 8/8, AEAD 소형 묶음 14/14, checkpoint·경계·예약 PG 복원 29/29 부분 PASS(원격 전송 BLOCKED)**, 외부 백업·자동화·운영 삭제 복원은 미검증. 운영 스케줄러·다중 호스트 CAS, 실제 Discord OAuth·가입, 공인 DNS/절대 사설 redirect·타 VPC/metadata·전범위 egress 보안·SP-04 잔여·SP-08 합성 이미지·대표 카드 부분 PASS(12/12, Edge 27/27), SP-11~12는 로컬 합성 검증 IN_PROGRESS(운영·격리·P2 공개는 NOT_RUN). **SP-10 PR #1 main 병합·push CI/승인형 preflight PASS, Environment 승인 후 실제 Pages 배포·원격 신규 URL 20/20 PASS, 과거 고유 URL 접근 18/18 재확인; `main` 보호/두 required Actions check PASS, 로컬 통합 234 PASS/1 SKIP, Cloudflare 실제 rollback 30/30 PASS, 합성 PG17 schema migration/rollback 13/13 PASS, 외부 감지·합성 알림 13/13 PASS, provider 직접 Pages Write 우회는 실제 FAIL**. 초기 TLS 실패는 보존했고 Pages Write 관리자 우회 FAIL 유지·제품 migration·전체 앱 OFF·Discord 전달은 NOT_RUN. [SP-02](../spikes/sp-02/RESULT.md) · [SP-03](../spikes/sp-03/RESULT.md) · [SP-04](../spikes/sp-04/RESULT.md) · [SP-05](../spikes/sp-05/RESULT.md) · [SP-06](../spikes/sp-06/RESULT.md) · [SP-07](../spikes/sp-07/RESULT.md) · [SP-08](../spikes/sp-08/RESULT.md) · [SP-09](../spikes/sp-09/RESULT.md) · [SP-10](../spikes/sp-10/RESULT.md) |
| T-004 | IN_PROGRESS | 승인된 AWS 서울 `t3.micro` 1대·암호화 gp3 8GiB의 Docker/재부팅 복구와 SSH 터널 API **90/90** PASS. Free Plan **FREE/ACTIVE·잔액 USD 121.15·만료 2027-02-25**, 월 USD 0.017 경보 `ALARM` 및 Gmail 수신 PASS. 관찰 유휴 **30.22분** 후 첫 API 200 및 warm 30/30, 별도 Neon TLS **60/60**·자연 절전 첫 연결 **1.087초** 및 실제 자기 세션 종료/재연결·안정 연결 10/10 PASS, 임시 **HTTPS 180/180**·403/404·정리 PASS(최장 21.1초 지연 보존). EC2/EBS/IPv4 사용량·단가 대조와 17개 리전 핵심 자원 조회 PASS, 11월 예상 결제 USD 0.00 및 자동 예산 조치 0개 확인. 최종 결산·크레딧 변동과 정식 HTTPS/운영 인증, DB 전체 장애는 미완료; [배포](../spikes/sp-01/evidence/aws-001/summary.md) · [비용](../spikes/sp-01/evidence/aws-006/summary.md) · [HTTPS](../spikes/sp-01/evidence/aws-003/summary.md) · [DB 복구](../spikes/sp-01/evidence/aws-004/summary.md) · [계획](AWS_TO_LOCAL_PLAN.md) |
| G-003 | IN_PROGRESS | **개발 PC와 다른 별도 보유 컴퓨터**로 무료 플랜 만료 전 안전 이전하고 공개/관리/복구 기능을 검증; 개발 PC는 일회용 합성 리허설만 수행. [D-003](DECISIONS.md) · [D-011](DECISIONS.md) |
| T-005 | IN_PROGRESS | 현 개발 PC의 합성 PG17 백업·복원·대상 DB 컨테이너 재생성 후 SHA 동일, Django 3경로 200 PASS. Tailscale 1.104.7·기기 연결 PASS, 루프백 접근 경계 **12/12 PASS**. 사용자 정책·HTTPS 활성화 후 **실제 Funnel 공개 TLS/인증·거부·재시작 9/9 PASS**, Funnel/Serve 해제·포트 닫힘 및 동일 PC HTTPS 재접속 차단 PASS. SP-05의 **합성 Origin/CSRF/쿠키·30분 세션 15/15 PASS**는 실제 운영 OAuth를 대체하지 않는다. **실제 이전 장비**, WAN/CGNAT·독립 외부망·운영 DB/이미지·Discord OAuth·노드 간 고정 주소 연속성·전체 리허설 **NOT_RUN**. [복원](../spikes/sp-01/evidence/local-migrate-002/summary.md) · [Funnel 실증](../spikes/sp-01/evidence/funnel-https-004/summary.md) · [Origin 모형](../spikes/sp-05/RESULT.md) · [D-004](DECISIONS.md) |
| T-006 | PLANNED | 단일 writer 전환과 공개/인증/삭제 E2E 검증 후 AWS 자원 정리 확인; [계획](AWS_TO_LOCAL_PLAN.md) |
