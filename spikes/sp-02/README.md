# SP-02 — DB·작업 예약·이식성 검증

- 기준: [`TECHNICAL_VALIDATION.md` 02-A~E](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `local-atomic-001`은 PostgreSQL 17 일회용 DB의 **02-A 동시 유일성/트랜잭션 일부**를 검증한다. 실제 스케줄러, lease·재시도, 서버 휴면·일별 작업, 코드·스토리지 이식 02-B~E는 **NOT_RUN**이다.
- 실제 Neon/운영 DB는 접근하지 않는다. PostgreSQL 17 Docker 이미지를 사용해 별도 `--internal` 네트워크·새 임시 볼륨·컨테이너를 만들고 호스트 포트를 열지 않으며, 성공/실패 모두 생성 자원을 정리한다.

## 실행

Docker Desktop과 Python 3.12가 활성인 프로젝트 루트에서 `python spikes/sp-02/run_local_atomicity.py --output spikes/sp-02/evidence/<new-run>/result.json`을 실행한다. 출력 파일이 존재하면 덮어쓰지 않는다.

20개 동시 등록/동시 업데이트를 각각 실행한다. `works.url_key UNIQUE`, `outbox(work_id,version) UNIQUE`, `WITH ... RETURNING`을 이용해 **같은 트랜잭션**에서 작품과 이벤트가 함께 기록되는지 확인한다. 재요청, 명시적 롤백, 중간 SQL 오류 뒤 연결 종료에 대해서도 작품·이벤트 모두 남지 않는지 검증한다.

DB outbox 트랜잭션 실험으로 작업 처리기의 실제 재시도·임대·알림·발행 성공까지 입증되지는 않는다. 실행 결과는 [RESULT.md](RESULT.md)에 기록한다.
