# SP-10 10-D Discord 전송·수신 ACK와 영속 원장 결합의 격리 계약 (2026-12-01)

- **실행 경계:** [전송 어댑터](../../discord_alert.py)와 [신규 테스트](../../tests/test_discord_alert.py)를 추가했다. 모든 HTTP는 가짜 transport 또는 monkeypatch한 로컬 HTTPSConnection이 처리했으며 **실제 Discord 네트워크 전송·계정·테스트 채널·수신은 NOT_RUN**이다. Webhook 비밀값은 설정하지 않았다.
- **전송 조건:** 공식 `discord.com` HTTPS webhook 호스트·경로만 허용, 사용자정보·쿼리·리다이렉트 거부, 최대 10초 타임아웃. 실제 전송 기능은 호출자가 `https_transport`를 명시적으로 주입해야만 활성화된다. 메시지의 `allowed_mentions.parse=[]`로 멘션을 막고, `wait=true`에 대한 HTTP **200+유효한 메시지 ID**만 성공 ACK로 인정한다. 204·3xx·4xx·5xx·응답 손상·네트워크 예외는 성공으로 기록하지 않는다. 반환 객체/진단에는 webhook URL·토큰·원격 본문·예외 전문을 넣지 않는다.
- **원장 연동:** `DurableAlertJournal` 기존 SQLite 임대·선점·중복 억제 계약에서 유효 ACK만 `delivery_succeeded`, 429/오류는 `delivery_failed`다. `Retry-After`가 기본 실패 재시도 간격보다 길면 올림한 값을 SQLite의 `next_due`에 보존하여 이른 재시도를 거부한다. 응답이 없거나 유효한 Retry-After를 제공하지 않으면 기존 설정된 재시도 간격을 유지한다.
- **검증:** [원시 pytest 기록](pytest-output.txt)에서 **SP-10 전체 207/207 PASS**, 신규 Discord 계약 테스트 **48 PASS**. 유효 ACK·무효/만료된 claim·429 180.2초 지연·HTTP 상태·예외 비밀 비노출·재시작 후 SQLite 중복 억제 등 로컬 합성 사례를 포함한다. Python 구문 검사 및 Git diff 공백 검사 PASS.
- **남은 조건:** 예약 GitHub 모니터는 여전히 읽기 전용이고 실제 Discord 어댑터 호출을 연결하지 않았다. 외부 상시 영속 SQLite 원장, 실제 채널 메시지·수신 확인·중복/유실, 전체 격리 클라우드 앱 OFF·복구 및 P1 서비스 운영은 **NOT_RUN**. 외부 POST 성공 직후 원장 기록 전에 프로세스가 중단되면 중복 전달 가능성이 남는다. SP-10 전체 `IN_PROGRESS`, D-009의 사용자 `ACCEPTED_RISK` 유지.
