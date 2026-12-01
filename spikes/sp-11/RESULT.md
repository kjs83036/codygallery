# SP-11 — 클릭 수집·정적 탐색 검증 결과

## local-001 (2026-12-02 KST) — 합성 SQLite·Node 모형

- **IN_PROGRESS (부분 PASS)**. [증거 요약](evidence/local-001/summary.md) · [Python JUnit](evidence/local-001/python-tests.xml) · [Node TAP](evidence/local-001/node-tests.tap).
- **SP-11-A — MOCK PASS / 실제 NOT_RUN:** 동기 가짜 브라우저 DOM에서 정상/오프라인/타임아웃/예외 × 30회, 총 120회 비차단 이벤트 코드 검증. `href`, `_blank`, 새 탭 기본 동작 변경 없이 함수가 즉시 끝나는지 확인. 실제 브라우저 새 탭·HTTP 수신률·백엔드 휴면/OFF 계측은 NOT_RUN.
- **SP-11-B — 합성 PASS 일부:** POST 및 공개 작품/현재 revision/HMAC digest 형식, 24시간 미만·정확히 24시간·동시 20건 중 1건, 숨김/낡은 revision 거부, 7일 경계/인기 동점 검사. 실제 P1 서명 쿠키 수신/서버 설정, 봇·미리보기 규약 TBD-03은 NOT_RUN.
- **SP-11-C — 합성 PASS 일부:** 0/1/12/13/25/100/1000개에 대해 JS·Python 단위 탐색의 중복/누락 0건, 인기/최신·제목/소개 검색·12개 페이지와 비공개 필드 검사. 실제 SP-08 UI·접근성·SP-01 성능 재측정 NOT_RUN.
- **SP-11-D — 합성 PASS 일부:** UTC 일별 비식별 집계 재실행 멱등, 7일 원시 클릭·중복키 정리 및 미집계 삭제 거부, 365일 집계 보관 후보 검사. 실제 예약 작업·PostgreSQL/운영 보관 정책(TBD-07)·무료 비용 계측 NOT_RUN.
- 실행 결과 **Python 31 PASS / Node 14 PASS**. 외부 네트워크 호출·계정·유료 자원 생성 없음. P2 공개/공급자 선정/실제 수집 성공은 여전히 검증 전이다.
