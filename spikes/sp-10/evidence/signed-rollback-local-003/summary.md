# SP-10 10-C 서명 원장·HTTP·실제 스키마 통합 리허설 — 2026-12-01

- **최종 결과:** [원시 JSON](result.json) `PASS 26/26`, PostgreSQL 컨테이너 및 임시 디렉터리 정리 확인. [실행기](../../run_signed_rollback_rehearsal.py), [서명 검증 어댑터](../../signed_release_adapter.py), [단위 회귀](../../tests/test_signed_release_adapter.py).
- **환경:** Windows 개발 PC의 Docker `postgres:17-alpine` 신규 일회용 컨테이너. `--network none`, 호스트 포트 게시 없음, DB 데이터 `tmpfs`; 공개 테스트 HTTP는 `127.0.0.1` 일회용 서버. 운영 Neon·AWS·Cloudflare·Discord·학생 데이터 및 기존 컨테이너는 변경하지 않았다.
- **안전 원장:** SP-09의 연속 HMAC 원장과 독립 체크포인트를 `load`로 매 공개 요청 및 합성 배포 요청에 확인했다. 안전 sequence `10→11`의 서명된 URL SHA-256 차단을 추가하면 기존 활성 버전 HTTP는 `503`으로 닫혔고, 동일 URL을 새 서명 sequence로 재포장해도 재노출은 거절됐다. 차단 URL이 없는 새 후보는 공개 `200`으로 복귀했다.
- **실제 스키마와 롤백:** 일회용 PostgreSQL 스키마 `2→3→2`를 트랜잭션으로 변경했다. 스키마 3에서 버전 2 전용 릴리스 HTTP `503`, 이전 코드 rollback 거부, 버전 3 호환 릴리스 `200`. 다시 스키마 2로 되돌린 직후 버전 3 전용 HTTP는 `503`, 안전 sequence 11을 유지한 호환 코드만 재활성화해 `200` 복귀했다. 구 URL 재노출 시도는 마지막까지 거부됐다.
- **원장 위조/후퇴:** 원장·체크포인트 전체를 예전의 유효한 서명 상태로 되돌려도 별도 신뢰 하한 `11`이 검사 실패를 일으켜 HTTP `503`. 체크포인트 변조 시 `503`, 정상 복구 후 `200`. 저장된 활성 파일을 읽은 뒤에도 digest를 다시 확인하도록 회귀를 추가했다.
- **초기 실패 기록 보존:** 첫 [001](../signed-rollback-local-001/result.json) 실행은 `25/25 PASS`. 재검증 [002](../signed-rollback-local-002/result.json)은 초기 컨테이너 준비 직후 SQL 준비 미확인 구간에서 `FAIL`(2개 사전 확인 후 예외). `pg_isready` 대신 사용자/DB로 `SELECT 1` 성공을 확인할 때까지 재시도하도록 변경했으며 최종 003은 **실제 인증 5회 시도 후 26/26 PASS**. 초기 실패를 성공으로 소급하지 않는다.
- **단위 검증:** `python -m unittest discover -s spikes/sp-10/tests -p test_signed_release_adapter.py -v`에서 서명 차단·인증/체크포인트 오류·스키마 변화·원장 재생·활성 파일 읽기 경합 등 **7/7 PASS**.

## 범위 및 남은 게이트

- 사용한 CI 영수증은 **합성**, 서명 키와 최신 신뢰 하한은 **같은 프로세스 메모리**의 일회용 값이다. 실행기에서 실제 PostgreSQL을 다뤘지만 **제품 Django 모델이나 운영 DB**는 아니다. 별도 키 보관·변경 원자성·원격 독립 저장소·전체 DB 백업/복구·삭제 이벤트에 대한 CDN 고유 URL 차단까지 입증하지 못한다.
- 기존 SP-04의 공개 Cloudflare 과거 고유 URL 제거는 `FAIL`, 공급자 alias `null` 사전 게이트는 `BLOCKED` 상태다. 관리자 직접 Pages Write 기술적 우회 `FAIL`은 D-009에 따라 **수용된 위험 `ACCEPTED_RISK`**, 차단 `NOT_REQUIRED`로 유지한다.
- **판정:** 10-C 격리 통합 가능성 `PASS`, SP-10 전체 `IN_PROGRESS`, 실제 제품/운영 공개·원격 안전 rollback `NOT_RUN`.
