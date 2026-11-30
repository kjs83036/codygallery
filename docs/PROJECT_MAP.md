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
| T-002 | IN_PROGRESS | 로컬 및 cloud-001 정적 브라우저 240/240, API 60/60, 링크 클릭 2/2, Render Suspend 중 정적 링크 10/10 PASS. cloud-003~013의 시계 상관을 포함해 Render 자연 cold **10/10**을 정식 인정했고 nearest-rank p95 **12.704초**로 01-C 제안 기준 10초는 FAIL. 시작 UTC 없는 12.44초 후보와 cloud-007 marker 오류 실행은 제외. Neon scale-to-zero **5/5** 반복에서 총 응답 p50 3.22초, p95 3.26초를 확인했고 과거 Pages 고유 URL 접근 지속도 확인. 실제 DB 장애 및 01-E 잔여는 SP-01, Discord는 SP-05, 안전 제거는 SP-04에서 계속 검증. [증거](../spikes/sp-01/RESULT.md) |
| T-003 | PLANNED | 해당 실험 기준 충족 |
| T-004 | IN_PROGRESS | AWS Free Plan 잔여 89일, 글로벌 EC2 컴퓨팅/스토리지 0, 서울 `t3.micro` 무료 적격 및 예산 알림 조회. 합성 Django pytest 6/6·Docker 빌드/API 3종 smoke PASS. 신규 EC2 생성은 비용/권한 게이트로 BLOCKED, AWS API 성능/Neon 연동 NOT_RUN; [증거](../spikes/sp-01/evidence/aws-preflight-001/summary.md) · [계획](AWS_TO_LOCAL_PLAN.md) |
| G-003 | PLANNED | 사용자 보유 컴퓨터로 무료 플랜 만료 전 안전 이전하고 공개/관리/복구 기능을 검증; [D-003](DECISIONS.md) |
| T-005 | PLANNED | 로컬 장비·HTTPS 외부 경로·Docker/DB/이미지·격리·복원 리허설 PASS; [계획](AWS_TO_LOCAL_PLAN.md) |
| T-006 | PLANNED | 단일 writer 전환과 공개/인증/삭제 E2E 검증 후 AWS 자원 정리 확인; [계획](AWS_TO_LOCAL_PLAN.md) |
