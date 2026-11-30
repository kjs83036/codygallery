# local-migrate-001 — 합성 PostgreSQL 백업·복원 및 Django 복귀

- 일시: 2026-11-30 KST. 관련 목표: G-003 / T-005, SP-01의 이식성 보조 검증.
- 실행 환경: 현재 Windows 개발 PC의 Docker 29.9.2, 캐시된 `postgres:17-alpine`과 `codygallery-sp01:aws-preflight-20261130` 이미지. 해당 PC가 2027년 이전에 사용할 **보유 이전 대상 장비**인지 확인하지 않았다.
- 실행: `python spikes/sp-01/scripts/rehearse_local_restore.py --output spikes/sp-01/evidence/local-migrate-001/result.json`.
- 외부 네트워크가 없는 일회용 Docker `--internal` 네트워크를 생성하고, 호스트 포트 공개 없이 새 PostgreSQL 17 컨테이너 2개를 시작했다. 기존 Neon `codygallery`·격리 Neon·AWS EC2의 DB 또는 설정은 변경하지 않았다.

## 수행 및 판정

1. 새 소스 PostgreSQL에 **합성 데이터 3건**과 전용 테이블을 생성하고 `pg_dump -Fc`로 백업했다. 백업 크기 **1,674 bytes**.
2. 별도 새 PostgreSQL에 `pg_restore --no-owner --no-acl --exit-on-error`로 복원했다. 정렬된 원본/복원 레코드 **3/3개**와 SHA-256 **일치 PASS**.
3. 원본 PostgreSQL 컨테이너를 **중지**한 뒤 복원 DB에 연결한 합성 Django 컨테이너에서 `/healthz/`, `/probe/`, `/readyz/` 각각 HTTP **200**, `X-Spike` 표시 확인 **PASS**.
4. 테스트 종료 후 새로 생성한 컨테이너·네트워크를 제거했다. 기존 테스트 컨테이너나 네트워크와 이름 충돌 없이 실행됐고, `docker ps` 및 이름 패턴 조회에 남은 자원 **없음 PASS**.
5. 원시 증거: [result.json](result.json). 테스트에 사용한 DB 암호·Django 키는 일회용이며 저장하지 않았다. 네트워크 내부 합성 DB 접속에 한해 TLS `disable`을 사용했다. 실제 원격 DB에 이 설정을 적용하지 않는다.

## 추가 검증

- 기존 개발 가상환경 `venvs/codygallery-sp01`로 `pytest spikes/sp-01/tests/test_spike.py -q`: **6/6 PASS**. 기본 시스템 Python에는 pytest가 없어 해당 첫 명령은 미실행 환경 오류였으며, 기존 가상환경으로 다시 실행해 성공했다.
- `python -m py_compile spikes/sp-01/scripts/rehearse_local_restore.py`: PASS. `git diff --check`: PASS. 관련 Markdown 상대 링크 존재 검사: PASS.
- `docker ps -a` 및 `docker network ls`에서 실험 이름 패턴 `cg-source-*`, `cg-target-*`, `cg-api-*`, `cg-restore-*` 잔여 없음: PASS.

**판정:** 소규모 합성 데이터의 PostgreSQL 백업·복원과 복원본 Django 연결 **PASS**. T-005 전체는 **IN_PROGRESS**다. 실제 이전 장비 CPU/RAM/SSD/전력/UPS·회선·CGNAT, 외부 고정 HTTPS, 앱 인증·이미지 및 상태 데이터·동시 쓰기 차단·증분 백업·롤백·장애 감지·운영 복구 **NOT_RUN**. 이 실험은 실제 Neon 데이터를 대상으로 하지 않았으므로 운영 RPO/RTO 입증이 아니다.
