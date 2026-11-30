# SP-10 Django migration 호스트 연결 준비 경계 재검증 (2026-12-01 KST)

## 실패 관찰과 조사

- 보호된 `main`의 [CI #46463830094](https://github.com/kjs83036/codygallery/actions/runs/46463830094)는 HEAD `9b8d2f20a2677555cef03594b43681e3742d7d40`의 `required-tests` 중 일회용 PostgreSQL 17 Django migration 단계에서 **FAIL(exit 2)**. 이에 따라 `candidate-only`는 `skipped`로 안전하게 중단했다.
- GitHub 원격 아티팩트 `sp10-local-smoke-46463830094-1`에서 확인한 `sp10-ci-django-migration/result.json`: `postgres_port_only_on_loopback`과 `postgres_uses_no_persistent_volume`만 2/2 PASS 이후 `OperationalError`, 전체 상태 **FAIL**, `cleanup_confirmed=true`. 이전 [PR #2 CI #46463555967](https://github.com/kjs83036/codygallery/actions/runs/46463555967)는 동일 테스트 단계에서 성공했다.
- 실패 당시 상세 연결 오류 메시지는 보고서에 저장하지 않았으므로 정확한 원인을 확정할 수 없다. 기존 실행기는 `docker exec` 내부 `pg_isready`만 확인한 뒤 호스트 `127.0.0.1`의 PostgreSQL 연결이 실제 인증 가능한지 기다리지 않았다. 컨테이너 내부 준비와 호스트 포트 연결의 경합 가능성을 줄이기 위해 호스트 연결 재시도·최종 실패 중단 게이트를 추가했다.

## 수정 및 검증

- [`run_django_migration_rehearsal.py`](../../run_django_migration_rehearsal.py)는 호스트 포트 `127.0.0.1`에서 실제 `psycopg` 인증 연결이 가능할 때만 migration으로 진행한다. 최대 60회, 0.25초 간격, 연결별 최대 2초 제한. 인증 정보는 결과·로그에 출력하지 않는다.
- 연결 처음 2회 실패 이후 성공, 설정한 재시도 한도 초과 시 fail-closed, 기존 증거 파일 보존 단위 테스트 **3/3 PASS**.
- [일회용 Windows Docker 실제 PostgreSQL17 검증](local-result.json): 초기 포트·호스트 인증·Django ORM 0001→0002→0001→0002·실패 트랜잭션·구버전 배포 차단 **18/18 PASS**, `host_connection_attempts=1`, 컨테이너/영구 볼륨 정리 확인. 결과 JSON SHA-256 `556ba005ce3e7716b3b7fb3e644f45ff22b6e69cae4ca05533721be174273851`.
- 로컬 SP-03/04/08/09/10 통합 `262 PASS / 1 SKIP / 27 subtests PASS`, `compileall spikes/sp-10` PASS.

## 판정

- 기존 CI #46463830094의 **FAIL은 유지**한다. 원격 새 `main` CI에서 해당 수정의 성공 여부를 다시 확인하기 전에는 GitHub 전제의 승인형 배포를 재개하지 않는다.
- 운영 제품의 migration·운영 DB 장애 복구·실제 사용자 데이터 이동은 **NOT_RUN**이다.
