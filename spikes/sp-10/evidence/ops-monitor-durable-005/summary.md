# SP-10 10-D 임대 만료 ACK 경계 보강 005

- 실행일: 2026-12-01 KST. [원시 증거](result.json): 일회용 SQLite·서로 다른 Python 프로세스 **11회**, **10/10 PASS**, 기록 이력 **13건**. 실제 외부 Discord/클라우드 자원은 사용하지 않았다.
- [004 최초 검증](../ops-monitor-durable-004/summary.md) 이후 코드 검토에서 선점 임대가 만료됐지만 아직 재선점하지 않은 구간에서 이전 보유자의 늦은 ACK가 기록될 수 있는 문제를 확인했다. [영속 알림 원장](../../durable_alert_journal.py)의 `delivery()`가 `now >= claim_until`이면 `alert_claim_stale`를 반환하도록 수정했다.
- 수정 후 만료 경계 `t=130`에 다른 선점 없이 늦은 ACK 거부 → 새 실행기 재선점 → 과거 ACK 거부 → 현재 ACK 성공, 1시간 중복 억제·재발 및 감사 이력 검증. 관련 [단위 테스트](../../tests/test_ops_monitor.py)와 [서명 통합 테스트](../../tests/test_signed_release_adapter.py) **14 PASS**.
- 동일 PC SQLite의 동시 실행기 선점 및 재시작만 실증했다. 실제 Discord 전송 뒤 ACK 누락은 중복 전송 가능, 운영 스케줄러·독립 모니터·클라우드 앱 전체 OFF·오프호스트 장애 내구성 **NOT_RUN**. SP-10 `IN_PROGRESS`, D-009 기존 위험 수용 정책 유지.
