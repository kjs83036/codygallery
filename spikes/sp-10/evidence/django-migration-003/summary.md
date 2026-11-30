# SP-10 Django ORM migration 실제 PG17 리허설 003

- 실행일: 2026-12-01 KST
- 범위: [SP-10 전용 합성 작품 Django 모델·migration](../../sp10_gallery_fixture/)과 일회용 PostgreSQL 17 컨테이너. Django 5.2.19 / psycopg 3.3.9 사용.
- [실행 코드](../../run_django_migration_rehearsal.py), [최종 원시 결과](result.json).
- **최종 17/17 PASS**, 컨테이너 제거/영구 데이터 볼륨 없음 확인 PASS.
- [GitHub Actions run #46451296699](https://github.com/kjs83036/codygallery/actions/runs/46451296699): tested HEAD `c2ccc45e26b10830042f17210012e25a4c46214a`, 필수 테스트 및 후보 생성 두 job 모두 `completed/success`, Ubuntu 회귀 **246 PASS / 2 SKIP**. 실제 다운로드한 `sp10-local-smoke-46451296699-1` 아티팩트(id `15394566715`, ZIP SHA-256 `64e9ff063d2d59654e47d9cafb08c2e2b894d63bc276571cc61ee7b9da9d74c9`)의 `sp10-ci-django-migration/result.json`을 확인해 **17/17 PASS**, `cleanup_confirmed=true`, `actual_product_django_migration=false`가 일치했다. 동일 아티팩트의 앱 OFF **10/10**, 릴리스 **15/15 PASS**도 재확인했다.

## 실제 확인

- Docker Postgres 포트는 호스트 `127.0.0.1`에만 바인딩했고, data 디렉터리는 tmpfs이며 영구 볼륨이 없음을 직접 검사했다.
- Django `MigrationExecutor`로 `0001_initial`을 적용해 작품 테이블을 만들고, 합성 데이터 3개를 기록했다.
- `0002_status`를 실제 적용해 `status` 열·기본값 `visible`을 확인하고, 기존 세 행의 SHA-256 요약이 불변임을 확인했다. `makemigrations --check --dry-run`으로 현재 ORM 모델과 migration 파일 일치도 검증했다.
- `0001_initial`로 되돌려 추가 열·migration 적용 이력 제거 및 원본 행 보존 확인, 다시 `0002_status`로 전진했다.
- 동일 PostgreSQL 트랜잭션 안에서 부분 DDL/데이터 변경 후 의도적 실패를 발생시켜 추가 열 미존재·Django 이력 유지·데이터 SHA 불변을 검증했다.
- 최종 DB schema에 구버전 앱의 지원 범위 `[2,2]`를 적용해 기존 SP-10 릴리스 게이트가 `schema_incompatible`로 배포를 거부하는 것을 확인했다.

## 이전 실행과 범위

- [001](../django-migration-001/result.json)은 초기 Django migration 파일과 모델 정의가 자동 생성 `id` 필드의 `auto_created`/`verbose_name`에서 달라 `makemigrations --check`가 `SystemExit`로 중단됐다. 원시 파일에는 통과한 8개 체크와 `IN_PROGRESS`가 남았고, 실제 실행은 **exit 1**이었다. 이를 최종 PASS로 취급하지 않는다.
- 해당 필드 선언을 수정하고 오류를 `FAIL`로 명시 기록하도록 보완한 [002](../django-migration-002/result.json)는 **16/16 PASS**였다.
- 003은 추가로 Docker 영구 볼륨 부재를 검증해 **17/17 PASS**했다.
- SP-01 Django는 health/ready/probe 합성 앱이며 실제 제품 모델·migration이 없다. 이번 결과의 `actual_product_django_migration=false`가 나타내듯 **정식 코디갤러리 제품 migration, 운영 Neon/AWS DB, 동시 쓰기·대용량 lock·백업 복구는 여전히 NOT_RUN**이다.
