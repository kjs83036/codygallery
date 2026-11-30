# SP-06 — URL 정규화와 접속 가능 판정

- 기준: [`TECHNICAL_VALIDATION.md` SP-06](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md` SP-06](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `url-001`은 06-A~C의 일부 오프라인 구문/비교키 시험이며, 실제 원격 접속 06-D/DB 동시성 06-E/마이그레이션 충돌 06-F는 **NOT_RUN**이다.
- 운영 정책 미확정(TBD-04/10)으로 HTTP와 HTTPS, 쿼리 순서, 해시 라우팅, 경로 대소문자를 **서로 다른 비교키**로 유지하는 임시 보수적 기준을 적용했다. 추적 매개변수도 사용자 결정 전에는 임의 제거하지 않는다.
- 이동 URL(`navigation_url`)은 입력 원본을 보존하고 비교키(`identity_key`)만 호스트 대소문자·기본 포트·빈 루트 경로를 정리한다. 이동 시 비교키로 리다이렉트하지 않는다.
- IP literal(공인 주소 포함), 비표준 포트, 유니코드 원문 호스트, `.local/.localhost/.internal` 및 모호한 수치 호스트는 현재 **지원 보류**. 정상 사이트의 과도한 거부 가능성을 정책·SP-07 검증 후 재평가한다.

## 로컬 재현

프로젝트 루트에서 기존 Python 3.12 개발 가상환경으로 `python -m pytest spikes/sp-06/tests -q --junitxml=spikes/sp-06/evidence/url-001/test-results.xml`. 외부 DNS/HTTP 요청, DB 쓰기·데이터 변경은 수행하지 않는다. [결과](RESULT.md) 참조.

**중요:** URL 파싱 성공은 외부 URL을 안전하게 열 수 있음을 의미하지 않는다. DNS 변경, 실제 연결 IP, redirect, 네트워크 egress 및 자격증명 격리는 별도의 **SP-07 실증** 없이 공개 요청 실행에 사용할 수 없다.
