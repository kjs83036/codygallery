# SP-06 결과 — 진행 중

## isolated-registration-001 — 합성 PostgreSQL 정규화 키·등록 경합 (2026-11-30 KST)

- [원시 결과](evidence/isolated-registration-001/result.json)와 [범위](evidence/isolated-registration-001/summary.md): 격리 PG17 **12/12 PASS**, 실험 컨테이너·볼륨·네트워크 제거 확인. 20개 동시 등록 1건·동일 표기키/숨김 중복 방지, 차단키 등록/수정 및 다른 작품 키 충돌 거부, 표기 수정/실질 URL 수정·version CAS 20개 경합을 확인했다.
- 구버전 합성 데이터 4개 중 새로운 정규화 키에 충돌하는 **1개 그룹·2개 행**을 식별하고 자동 병합·삭제 없이 4개를 보존했다. **06-E/F 일부 PASS**. 운영 Django API 연결·차단 정책 승인·실제 DB 마이그레이션은 NOT_RUN.
- URL 06-D의 실제 공인 DNS·redirect·HTTP 판정은 SP-07의 완전한 egress 정책이 검증될 때까지 NOT_RUN. SP-06 전체 **IN_PROGRESS** 유지.

## url-001 (2026-11-30 KST)

- **로컬 오프라인 46/46 PASS:** [`test-results.xml`](evidence/url-001/test-results.xml), [`테스트`](tests/test_normalize_url.py), [`정규화 함수`](normalize_url.py). 잘못된 IDNA 펀니코드와 방향 전환·제로폭 Unicode 제어문자 입력의 거부 회귀 3건을 추가했다.
- 허용/표기: HTTP(S), 호스트 대소문자·기본 포트·루트 슬래시, 경로/쿼리/해시 경계와 입력 이동 URL 보존.
- 거부: 스킴/사용자정보/비표준 포트/제어문자·역슬래시/모호한 도메인/사설 및 IP literal/로컬 호스트/잘못된 URL/길이 초과. 모든 IP literal 차단은 **현 실험의 보수적 정책 후보**이며 네트워크 검사 입증으로 보지 않는다.
- 처음 42/43으로 `.local` 호스트 허용 결함이 드러났고 차단 규칙을 보완하여 다시 43/43 PASS.
- 06-A~C 일부 **PASS**, SP-06 전체 **IN_PROGRESS**. 06-D/E/F, 정상 사이트 수용률, URL·중복·차단 정책 확정, SP-07 실제 격리 **NOT_RUN**.

## 다음 게이트

1. TBD-04/10의 HTTP와 HTTPS, 추적 파라미터, 해시, 비표준 포트/IDN·공인 IP, 경로/쿼리의 비교 정책을 결정 전용 표로 검토한다.
2. 통제된 공개 테스트 서버에서 정상·로그인·redirect·404·429·TLS 오류·timeout을 SP-07 실격리 상태에서 계측한다.
3. 합성 PostgreSQL에서 중복 동시 등록/수정과 정책 버전 변경 충돌을 확인한다. 기존 Neon과 운영 데이터에는 쓰지 않는다.

2026-12-02 [mixed-identity-local-001](evidence/mixed-identity-local-001/summary.md): 원문 4종의 실제 정규화→동시 등록 20건에서 한 행·원본 이동 URL 보존, 기능 쿼리 순서/해시/HTTP(S) 6종 구분 보존을 추가해 격리 PG17 **15/15 PASS**, 정리 확인. 기존 임시 정책 유지. 차단키 삽입과 등록 동시 경합·운영 API·외부 연결·마이그레이션은 NOT_RUN, 전체 IN_PROGRESS.
