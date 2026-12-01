# SP-10 격리 HTTP 실제 장애·복구와 Discord 자동 전송 (2026-12-01 KST)

- 구현: [PR #40](https://github.com/kjs83036/codygallery/pull/40) MERGED, main SHA 76e5cfddb4a12d2d62505bdbd11ea12763dfcb97. 필수 CI [#46664609086](https://github.com/kjs83036/codygallery/actions/runs/46664609086) 두 작업 SUCCESS.
- 실제 GitHub Actions [#46664877307](https://github.com/kjs83036/codygallery/actions/runs/46664877307): workflow_dispatch, completed/success, 공개 Artifact sp10-discord-http-outage-46664877307/result.json 다운로드 후 [원시 결과](result.json) 보존. 비밀값·웹훅 URL·Discord 메시지 ID는 보존하지 않는다.
- 실제 GitHub Runner의 격리 127.0.0.1 HTTP 서버에서 200→503→503→200→200을 순서대로 만들고 매 단계 두 번 실제 HTTP GET으로 점검. 정상·장애·중복·복구·안정 **5/5 PASS**. 장애 시 두 번 연속 **503/503**, 복구 시 두 번 연속 **200/200**.
- **Discord 실제 API ACK:** 장애 메시지 한 번 및 복구 메시지 한 번 각각 **HTTP 200 ACK**, 같은 장애 지속 시 **DEDUPLICATED**, 정상 시 발송 0건. 원격 JSON과 성공한 GitHub 작업에서 확인했다.
- 기존 자동감시의 SQLite 중복 상태와 HTTPS webhook 전송 계약을 재사용한다. 경보 본문에는 격리 Runner HTTP 테스트 대상을 명시하므로 실제 코디갤러리 제품 장애로 오인하지 않는다. 로컬 관련 pytest **61 PASS**.
- **경계:** GitHub 예약 schedule 이벤트 발화·클라우드 Pages/AWS 전체 장애·제품 인증·운영 DB·오프호스트 영구 안전 원장 **NOT_RUN/NOT_OBSERVED**. 이번 검증은 동일 GitHub 실행 내 SQLite 지속만 입증하며 여러 예약 실행 사이의 영구성을 보장하지 않는다. Discord 채널 화면의 신규 2건 확인은 **NOT_RUN**(API ACK와 구분).

판정: **격리 실제 HTTP 장애→조건부 Discord ACK·복구 실전 전송 PASS**, SP-10 10-D **부분 PASS / 전체 IN_PROGRESS**.
