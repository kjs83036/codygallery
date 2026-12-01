# local-001 — SP-11 합성 클릭·인기순·정적 탐색

- 환경: 2026-12-02 KST, Windows PowerShell, Python 3.12.10, Node 26.13.0, 로컬 파일 SQLite 및 모의 DOM/전송. 이전 SP-05 7일 방문 쿠키의 **검증된 HMAC digest 전달**을 전제로 한 독립 모형.
- 코드: `click_collector.py`, `catalog_search.js`, `click_beacon.js`와 `tests/test_click_collector.py`, `tests/browser_contract.test.cjs`.
- 재실행: `python -m pytest spikes/sp-11/tests -q --junitxml=spikes/sp-11/evidence/local-001/python-tests.xml` → **31 passed**; `node --test spikes/sp-11/tests/browser_contract.test.cjs` → **14 passed / 0 failed**. 원시 증거 [Python JUnit](python-tests.xml) · [Node TAP](node-tests.tap).
- 합성 데이터: `.invalid` 링크, 무작위로 간주한 hex digest, SQLite 파일은 개별 테스트마다 임시 생성·정리. 실제 쿠키, 개인 IP, 브라우저 지문·운영 토큰 저장 없음.

## 확인한 경계

- 동일 digest·작품 24시간 미만 중복 제외/정확히 24시간 포함, 동시 20요청 중 1개만 성공, 다른 방문자·작품 독립, GET/HEAD/미리보기·잘못된 ID/미공개·과거 revision 거부.
- URL revision 변경 이전 기록은 현재 순위에서 제외, 동점 최초 등록일 최신순, 정확히 7일 경계 밖 클릭 제외, 공개 snapshot은 카드 필드·순서 ID만 제공(클릭수/익명 digest 비공개).
- 목록 0/1/12/13/25/100/1000개 각각 12개 단위 Python/Node 페이징 전체 조회에서 누락·중복 0건. 이름·소개 검색과 인기/최신 정렬, 빈 결과 확인.
- UTC 완료 일자의 일별 집계 2회 반복에도 개수 동일, 원시 이벤트·중복키 만료 정리, 집계 전 이벤트가 만료된 경우 보수적으로 삭제 거부, 비식별 집계 365일 만료.
- 모의 이벤트 전송 정상/오프라인/타임아웃/예외 네 시나리오 각 30건, 총 120건에서 네트워크 비동기 결과를 기다리지 않는 코드 흐름 확인. CSRF 토큰 전달 및 부재 때 fail closed, 클릭 기본 동작 변경 없음.

## NOT_RUN 및 판정 한계

- 실제 Edge/Chrome·탭 열기·키보드 탐색/접근성, 서버 POST 전달/수신률, 백엔드 실제 OFF·휴면, 원격 origin CSRF/CORS/SameSite, DB 장애·실제 네트워크 latency는 **NOT_RUN**. Node DOM mock의 120회는 실브라우저 이동 120회를 의미하지 않는다.
- 실제 PostgreSQL/비식별 집계 운영 스케줄, 5/15/60분 순위 갱신 주기와 발행량·무료 한도·CDN 반영, 방문 쿠키 검증 API 결합, 로깅 정책 TBD-03/07/09, 봇/미리보기 완전 차단은 **NOT_RUN**. 개발 비용·운영 무과금 검증이 아니다.
- 합성 모델의 365일은 달력상 1년 정책의 최종 해석이 아니라 실험 후보. 유효 클릭은 외부 방문 성공이나 전환으로 계산되지 않음. 전체 SP-11 **IN_PROGRESS**.
