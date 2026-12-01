# SP-09 단조 신뢰 하한 계약 독립 재실행 (2026-12-01 KST)

- [원시 JSON](result.json) · [실행기](../../run_monotonic_floor_sim.py). 8개 동시 writer의 CAS 단일 승자, 하한 역행, floor 조회·부분 게시 장애, 무결성 확인 등 **9/9 PASS**.
- 원시 실행 판정은 PARTIAL_PASS_PRIOR_GAP_REMAINS. 서명 원장과 checkpoint를 함께 롤백하더라도 **독립된 최신 floor가 있을 때만** 과거 안전 상태의 재승인을 차단한다. 지난 [trust-domain-001](../trust-domain-001/summary.md)의 **floor까지 공동 롤백하면 과거 상태 허용 GAP_CONFIRMED**는 그대로 유지된다.
- 현 시험은 단일 프로세스·임시 파일·메모리 API이며 **독립 오프호스트 영구 저장소, 실제 ACL, 영구 키와 복구, 분산 원자적 CAS, 크로스 리전 장애/복구는 NOT_RUN**. 과거 외부 전송 BLOCKED_TOOL_SAFETY 유지.

판정: **로컬 계약 재현 PASS / SP-09 영구 안전 기록 게이트 IN_PROGRESS**.
