# SP-10 PostgreSQL schema migration/rollback 002

- 실행일: 2026-11-30 KST
- 환경: 일회용 `postgres:17-alpine`, `--network none`, 호스트 포트 미공개, 합성 데이터 3건만 사용.
- [최종 원시 결과](result.json): **13/13 PASS**, 컨테이너 정리 PASS.

## 검증 내용

- schema v2의 `works(id,url_key,title)`과 합성 3행을 생성하고 원본 행 digest를 기록했다.
- 실제 transaction으로 v2→v3 migration을 수행해 `status` 열과 기본값을 추가하고 schema version 3을 기록했다. 행 digest 보존과 3/3 기본값 적용 PASS.
- 실제 transaction으로 v3→v2 rollback을 수행해 `status` 열을 제거하고 schema version 2로 복원했다. 원래 열 구조와 행 digest가 동일함을 확인했다.
- 다시 v3으로 올린 뒤 v4 후보 migration 안에서 열 추가·version 변경 후 의도적 오류를 발생시켰다. transaction 전체가 rollback되어 schema version은 3, 부분 열은 없음, 행 digest는 동일했다.
- 실제 DB schema version 3을 `release_gate.validate_candidate()`에 전달해 schema 1~2만 지원하는 구버전 앱 rollback이 `schema_incompatible`로 차단되는 것을 확인했다.

## 실패 기록과 제한

- [001](../schema-migration-001/result.json)은 체크 시작 전 Docker 명령이 `process_failed:docker`로 끝난 **FAIL 0/0**이다. 임시 컨테이너는 정리됐고 직후 `postgres:17-alpine` 이미지/`--network none` 실행을 재확인했다. 오류 보고를 보강한 뒤 002에서 동일 목표를 재실행해 통과했다.
- 합성 schema와 합성 데이터만 사용했다. 실제 제품 Django migration 파일, 운영 Neon/AWS DB, 동시 쓰기 중 migration, 대용량 table lock/소요 시간, backup 기반 복원은 **NOT_RUN**이다.
