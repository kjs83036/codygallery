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
| T-003 | PLANNED | 해당 실험 기준 충족 |
| T-004 | IN_PROGRESS | 승인된 AWS 서울 `t3.micro` 1대·암호화 gp3 8GiB의 Docker/재부팅 복구와 SSH 터널 API **90/90** PASS. Free Plan **FREE/ACTIVE·잔액 USD 121.15·만료 2027-02-25**, 월 USD 0.017 경보 `ALARM` 및 Gmail 수신 PASS. 관찰 유휴 **30.22분** 후 첫 API 200 및 warm 30/30, 별도 Neon TLS **60/60**·자연 절전 첫 연결 **1.087초** 및 실제 자기 세션 종료/재연결·안정 연결 10/10 PASS, 임시 **HTTPS 180/180**·403/404·정리 PASS(최장 21.1초 지연 보존). EC2/EBS/IPv4 세부 청구·잔액 변화와 정식 HTTPS/운영 인증, DB 전체 장애는 미완료; [배포](../spikes/sp-01/evidence/aws-001/summary.md) · [비용](../spikes/sp-01/evidence/aws-002/summary.md) · [HTTPS](../spikes/sp-01/evidence/aws-003/summary.md) · [DB 복구](../spikes/sp-01/evidence/aws-004/summary.md) · [계획](AWS_TO_LOCAL_PLAN.md) |
| G-003 | PLANNED | 사용자 보유 컴퓨터로 무료 플랜 만료 전 안전 이전하고 공개/관리/복구 기능을 검증; [D-003](DECISIONS.md) |
| T-005 | PLANNED | 로컬 장비·HTTPS 외부 경로·Docker/DB/이미지·격리·복원 리허설 PASS; [계획](AWS_TO_LOCAL_PLAN.md) |
| T-006 | PLANNED | 단일 writer 전환과 공개/인증/삭제 E2E 검증 후 AWS 자원 정리 확인; [계획](AWS_TO_LOCAL_PLAN.md) |
