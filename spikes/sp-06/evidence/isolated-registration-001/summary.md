# isolated-registration-001 — 격리 PG17 URL 등록·마이그레이션 실험

- 일자: 2026-11-30 KST. [원시 결과](result.json) **12/12 PASS**, `cleanup_confirmed=true`. [실행기](../../run_isolated_registration.py)는 자동 생성한 이름의 `postgres:17-alpine` 컨테이너·볼륨·`--internal` 네트워크만 사용하고 호스트 포트를 공개하지 않는다. 사후 Docker 목록에서도 실험 리소스 0건 확인.
- 06-E 일부: 동일 정규화 URL을 20개 요청이 동시에 삽입해도 UNIQUE 제약으로 1건만 남았다. 호스트 대소문자/기본 포트가 같은 비교키가 되는 점 확인. 숨김 작품의 중복 등록, 차단 URL 등록·URL 변경, 다른 작품의 키로 변경 시도는 막고 기존 값을 유지했다. 표기만 수정한 경우 버전을 유지하고, 의미 있는 URL 변경은 버전 갱신·20개 동시 version CAS에서 1건만 성공했다.
- 06-F 일부: 구버전 데이터 중 `https://Example.invalid`와 `https://example.invalid:443/`가 **같은 새 비교키** `https://example.invalid/`로 충돌하는 그룹 1개·행 2개를 발견했다. 기존 4개 행은 모두 그대로 보존하고 경로 대소문자 구별을 확인했다. 자동 병합·삭제·운영 데이터 수정을 하지 않았다.
- **한계:** 이는 합성 DB에서의 DB 제약·트리거 및 정규화 함수를 함께 검증한 사례다. 운영 모델의 권한·차단 정책이 확정됐거나 실제 Django 등록 API와 통합된 것은 아니다. 외부 추천/수강생 중복 범위(TBD-10), 비교키 정책(TBD-04), 06-D 실제 DNS·HTTP/redirect·TLS, 실제 마이그레이션은 NOT_RUN.
