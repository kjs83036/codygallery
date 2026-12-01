# SP-09 신뢰 하한·서명 checkpoint 회귀 재확인 (2026-12-02 KST)

- 기준 구현: `main` HEAD `44f887e6080ab2f9a48e76476031849c2f65914f`. 기존 `codygallery-sp01` Python 환경을 이용해 `spikes/sp-09/tests/test_sqlite_floor.py`, `test_monotonic_floor_api.py`, `test_trusted_checkpoint.py`를 실제 실행했다.
- 결과: **35 passed / 1 skipped / 8 subtests passed**. 6개 프로세스 CAS, floor·checkpoint rollback 경계, 서명 원장 검증 및 실패 차단의 로컬 회귀이며 운영 환경 시험이 아니다. skip은 별도 플랫폼 경계에서 기대되는 기존 항목이다.
- 기존 [sqlite-floor-local-001](../sqlite-floor-local-001/summary.md)의 **동일 PC 원장·checkpoint·SQLite floor 공동 rollback `GAP_CONFIRMED`**는 이번 PASS에도 해소되지 않았다. 독립 오프호스트 불변 anchor, 영구 키·ACL, 실제 타 장치 복원 및 운영 자동화는 **NOT_RUN**. 이전 원격 전송에 대한 `BLOCKED_TOOL_SAFETY`도 유지한다.

판정: **로컬 회귀 PASS / 공동 rollback GAP_CONFIRMED / SP-09 IN_PROGRESS**.
