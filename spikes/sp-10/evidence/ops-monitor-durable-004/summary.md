# SP-10 10-D SQLite 원장·독립 프로세스 재시작 004

- 실행일: 2026-12-01 KST
- 범위: 합성 `backend_down` 사건, 로컬 임시 SQLite 파일, 독립 Python 프로세스 10개. 외부 Pages·Discord·실제 앱은 조작하지 않았다.
- 사전 결함 재현: 기존 메모리형 `AlertLedger`는 전달 완료 전 같은 사건을 재관찰하거나 별도 인스턴스가 같은 사건을 관찰하면 모두 `notify=true`를 반환한다. 프로세스 재시작 뒤에는 앞선 전달 상태가 유실된다.
- 보강: [`durable_alert_journal.py`](../../durable_alert_journal.py)의 SQLite `BEGIN IMMEDIATE` 원자적 선점·임대 만료 재선점·지난 선점 ACK 거부·전달 성공 중복 억제·전달 실패 재시도·해결 후 재발·사건별 누적 관찰 이력을 추가했다. 기존 메모리형 API와 003 실험 증거는 유지한다.

## 확인 결과

- [원시 결과](result.json): 독립 프로세스 전환 10회, 영구 감사 이력 13건, **9/9 PASS**. 30초 임대 만료 전 관찰 억제/경계 재선점, 오래된 선점 ACK 거부, 전달 성공 이후 3600초 중복 억제/경계, resolve 후 새 사건 인지, 감사 순서와 사건 세대 증가를 검증했다.
- 관련 [`test_ops_monitor.py`](../../tests/test_ops_monitor.py): **7/7 PASS**(기존 3 + 신규 4). 동시 실행기 8개의 SQLite 선점은 단 1개만 허용하고, 관찰 8개 모두 감사 기록에 남았다. 실패 전달 60초 경계, 역행 시각·잘못된 ACK/입력 거부와 트랜잭션 기록 보존을 확인했다.
- `spikes/sp-10/tests` 전체: **145 PASS**. `git diff --check` **PASS**.

## 제한 및 다음 통합

- 이 결과는 로컬 파일의 **프로세스 간 상태 지속**과 단일 호스트 SQLite 직렬화 검증이다. 감사 테이블은 애플리케이션이 추가 기록하는 형태이며 불변/외부 저장소·변조 방지나 호스트 장애 복구를 증명하지 않는다.
- 선점 후 실제 외부 발송 직전에 프로세스가 중단되면 임대 기간 뒤 재전송할 수 있다. 외부 전달이 이미 성공했지만 ACK가 실패해도 중복 가능성이 있으므로 **정확히 한 번 Discord 발송 보장은 미검증**이다.
- `actual_discord_delivery=false`, `actual_full_app_shutdown=false`, `actual_external_monitor_scheduler=false`. 클라우드 전체 앱 OFF, 실제 독립 스케줄러·경보 수신, Discord 발송·실패·중복, 다중 호스트 영속 저장은 **NOT_RUN**. SP-10 10-D 운영 검증은 계속 `IN_PROGRESS`다.
