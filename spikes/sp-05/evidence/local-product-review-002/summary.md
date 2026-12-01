# local-product-review-002 — SP-05 독립 리뷰 결함 보완

- 실행: 2026-12-02 KST, Python 3.12 / Django / pytest, 일회용 SQLite와 모의 Discord 전송만 사용.
- 원시 증거: [재검증 JUnit](test-results.xml). `python -m pytest spikes/sp-05/tests -q --junitxml=spikes/sp-05/evidence/local-product-review-002/test-results.xml` → **80 passed, 122 subtests passed**.
- 기존 `local-product-001` 실행 뒤 독립 검토에서 3건의 결함을 식별했다. 초기 회귀에서는 삭제 ID 테스트가 `FAIL 1/78`, 원인 분석 후 수정·재실행으로 전체 PASS를 확인했다.

## 수정 및 직접 재검증

1. `works(id INTEGER PRIMARY KEY)`의 마지막 삭제 ID 재사용을 `AUTOINCREMENT`로 차단. A 작품 최종 삭제→다른 소유자 B 등록 시 `id(B)>id(A)`이며 이전 A의 신고 GET/POST·수정·삭제 모두 `404`, B 이름·소유권 불변.
2. 방문자 쿠키 HMAC 서명이 비ASCII일 때 `hmac.compare_digest` 예외가 서버 500으로 전파될 수 있어 정규식 `[0-9a-f]{64}` 선검증. 비ASCII 조작 쿠키 POST `403`, GET `200`과 신규 유효 쿠키 발급 확인.
3. 공백을 포함한 이름 원문이 50자를 초과해도 `name.strip()` 길이만 검사하여 등록되던 제한 우회를 방지. 공백 1000개+문자 및 51자 입력 거부, 공백 포함 총 50자 허용.

## 보존 및 한계

- 검토 이전 `local-product-001/test-results.xml`은 이 보존 요청을 받기 전 반복 시험 과정에서 덮어써졌으며 당시 바이트 그대로는 복원할 수 없다. **이 디렉터리의 별도 JUnit만 독립 리뷰 후 최종 기록으로 사용한다.** 과거 결과를 새 PASS로 소급 대체하지 않는다.
- 이는 합성 SQLite 계약이다. 운영 DB migration, Discord 실계정, 게시된 CDN 긴급 삭제, 신고 데이터 정책 TBD-07 및 사용자의 최종 E2E는 NOT_RUN.
