# SP-02 결과 — 진행 중

## local-atomic-001 (2026-11-30 KST)

- 격리된 PostgreSQL 17에서 [`result.json`](evidence/local-atomic-001/result.json) **8/8 PASS**.
- 동일 정규화 키를 사용하는 동시 등록 **20개 → 작품 1건·outbox 1건**. 동일 등록 재요청에도 이벤트 중복 0건. 20개 등록 요청 실행 구간 관측 약 **0.828초**(해당 로컬 환경의 단일 표본).
- 명시적 ROLLBACK과 트랜잭션 내 SQL 오류에 대해 미커밋 작품/이벤트 0건. 버전 1에 대한 동시 업데이트 20개 → 버전 2 한 건·업데이트 이벤트 한 건.
- 테스트 전용 컨테이너·볼륨·네트워크 `cleanup_confirmed=true`, 별도 Docker 목록 조회 잔존 0. 기존 Neon/Cloudflare/AWS는 무변경.
- **02-A 일부만 PASS**, SP-02 전체 **IN_PROGRESS**. URL 키의 정책 선택(TBD-04/10)은 SP-06에서 별도로 검증하고, DB 거래·실제 예약 실행기·동일 이미지 이전과 정적 발행은 02-B~E, SP-03/09에서 **NOT_RUN**.

## 로컬 자원 정리 회귀 (2026-11-30 KST)

- [`local-atomic-002`](evidence/local-atomic-002/result.json) **8/8 PASS**, [`local-atomic-003`](evidence/local-atomic-003/result.json) **FAIL(0건 실행)**: Docker의 부재 응답 `network ... not found`를 검사기가 미확인 상태로 분류해 실험 시작 전에 거부했다. 원격/기존 자원은 건드리지 않았고 `cleanup_confirmed=true`였다.
- Docker `inspect` 오류를 실제 부재·자원 존재·데몬 접근 불능으로 구분하도록 수정한 후 [`local-atomic-004`](evidence/local-atomic-004/result.json) **8/8 PASS**, `cleanup_confirmed=true`. 명령이 자원을 생성한 직후 오류를 반환해도 생성 시도를 추적하고 정리하도록 수정했다. 데몬 상태를 확인할 수 없으면 `cleanup_confirmed=true`로 오표시하지 않는다.

## 후속

SP-03 [outbox 통합 리허설](../sp-03/RESULT.md)에서 단일 코디네이터의 PG17 선점·임대 만료·token fencing·재시도·ACK 및 로컬 공개 검증 **28/28 PASS**를 추가했다. 이는 작업 예약 시스템의 실제 휴면/중단·다중 노드 운영 증거가 아니므로 **SP-02 IN_PROGRESS**를 유지한다.

예약 작업 lease/중복 기동/작업 실패·재시도(02-B), 실제 휴면 중 스케줄 누락/회복(02-C), 알림·backoff(02-D), 동일 이미지/DB/이미지 스토리지 조합의 별도 Compose 이식(02-E)를 전용 합성 실험으로 검증한다. 기존 Neon 데이터에 쓰기·강제 장애를 일으키지 않는다.

2026-12-02 [SP-03 process-recovery-001](../sp-03/evidence/process-recovery-001/summary.md): 실제 별도 소비자 ACK 직전 비정상 종료(73), lease 만료 전 거부, 만료 후 독립 프로세스 2개 경합 중 한 번 ACK·스냅샷 증가 0을 포함해 **32/32 PASS**, 일회용 DB 정리 확인. 가상 lease 시계이므로 02-B 일부 PASS이며 실제 예약/휴면·재시도 상한 및 이식은 NOT_RUN. 전체 IN_PROGRESS.
