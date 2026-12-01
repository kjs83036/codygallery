# SP-10 10-D 실제 외부 HTTPS + SQLite 독립 실행기 002

- 실행: 2026-12-01 KST, Windows / Python 3.12.10. 기존 코드 기준 커밋 `be67d07`에서 신규 [외부 실행기](../../run_external_durable_probe.py)를 추가해 검증. 원본 [결과](result.json)와 [SQLite 감사 내역 추출](journal.json)을 함께 보관한다.
- **PASS (12/12):** 각기 다른 Python 프로세스 **8개**, 실제 HTTPS GET **11회**. SP-10 전용 Pages canonical `https://codygallery-sp10-20261130a.pages.dev/`는 HTTP `200`, 검증된 HTML SHA-256 `1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd`와 일치했다. 존재하지 않는 `deadbeef` 배포 별칭은 3회 모두 HTTP `404`였다.
- **실제 주기 확인:** 한 프로세스에서 연속 요청 2회를 100ms 간격 설정으로 실행했고, canonical 두 점검 시작 시각 차이는 **234.216ms**였다. 테스트의 `--worker --count`는 횟수가 정해진 실행기이며 운영 상시 스케줄러를 구성한 결과는 아니다.
- **합성 사건 재현:** 실제 canonical 서비스를 건드리지 않고 기대 SHA-256만 의도적으로 잘못 설정해 HTTP `200`의 `body_mismatch`를 장애로 판정했다. 첫 사건에서 1회 모의 알림 선점, 같은 프로세스 및 재시작 프로세스에서 중복 억제, 기대 digest 복원으로 해결, 새 불일치로 재발, 두 번째 정상으로 복구를 확인했다. 존재하지 않는 별칭의 HTTP `404` 역시 최초 선점·반복/재시작 억제를 확인했다. 실제 서비스 장애나 수동 종료를 일으킨 실험은 아니다.
- **SQLite 감사 이력 16건:** `observed` 7, `claimed` 3, `delivery_succeeded` 3, `resolved` 2, `reopened` 1. `delivery_succeeded`는 외부 채널에 아무것도 보내지 않은 **SQLite 로컬 모의 ACK**이며 실제 메시지 수신의 증거가 아니다. 경보 키 접두사 `external-probe-sim:`으로 제품 사건 키와 분리했다.
- **회귀:** 신규 테스트 8건 및 기존 원장/HTTP 감지 테스트를 합쳐 **15 PASS** (`test_external_durable_probe.py`, `test_ops_monitor.py`). 문법 컴파일과 `git diff --check`도 PASS.
- **NOT_RUN:** 실제 클라우드 전체 앱 OFF·복구, 실제 Discord 전송·수신·실패·중복, 상시 외부 스케줄러, 호스트 외부 원장/장애 복원, 제품 운영 감지. 따라서 이 결과는 **외부 읽기 전용 감지와 같은 호스트 SQLite 지속성의 부분 PASS**이고 SP-10 전체 완료를 뜻하지 않는다. D-009의 기존 사용자 위험 수용 및 provider 우회 기술적 FAIL 판정은 변경하지 않는다.
