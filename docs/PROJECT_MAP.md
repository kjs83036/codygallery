# 프로젝트 목표 지도
```mermaid
flowchart TD
 G001[안전하고 빠른 작품 갤러리] --> G002[P0 기술 검증]
 G002 --> T001[P0-00 실험 준비]
 G002 --> T002[SP-01 무료 호스팅과 성능]
 G002 --> T003[SP-02~12 후속 검증]
```
| ID | 상태 | 완료 조건 |
|---|---|---|
| G-001 | PLANNED | 요구사항 및 공개 게이트 충족 |
| G-002 | IN_PROGRESS | P0 필수 증거 확보 |
| T-001 | DONE | 환경, 기준, 저장소 및 로컬 재현 도구 확보; [증거](../spikes/sp-01/RESULT.md) |
| T-002 | IN_PROGRESS | 로컬 및 cloud-001 정적 브라우저 240/240, API 60/60, 링크 클릭 2/2, Render Suspend 중 정적 링크 10/10 PASS. cloud-003~013의 시계 상관을 포함해 Render 자연 cold **10/10**을 정식 인정했고 nearest-rank p95 **12.704초**로 01-C 제안 기준 10초는 FAIL. 시작 UTC 없는 12.44초 후보와 cloud-007 marker 오류 실행은 제외. Neon scale-to-zero **5/5** 반복에서 총 응답 p50 3.22초, p95 3.26초를 확인했고 과거 Pages 고유 URL 접근 지속도 확인. 실제 DB 장애 및 01-E 잔여는 SP-01, Discord는 SP-05, 안전 제거는 SP-04에서 계속 검증. [증거](../spikes/sp-01/RESULT.md) |
| T-003 | PLANNED | 해당 실험 기준 충족 |
