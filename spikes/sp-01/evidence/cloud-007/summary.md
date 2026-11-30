# cloud-007 Render 자연 cold 제외 실행

확인일: 2026-11-30 KST. cloud-006 이후 장시간 유휴 상태에서 Render Free 서비스의 자연 cold 요청을 1회 실행했으나, 측정 명령의 본문 marker를 잘못 지정해 정식 자연 cold 시리즈에서는 제외한다.

## 관찰

- cloud-006 요청 이후 Application Logs에서 **01:15:57 KST / 16:15:57 UTC** `Handling signal: term` 및 master shutdown을 확인했다.
- 그 이후 09:50까지 별도 Gunicorn start 로그가 없어 장시간 유휴 상태가 유지됐다.
- 클라이언트 요청 시작: `2026-11-30T00:50:29.763748+00:00`.
- HTTP **200**, 총 **12,340.44ms**, 같은 응답의 `X-Spike-Server-UTC=2026-11-30T00:50:44.157916+00:00`.
- Render Gunicorn start: **00:50:37 UTC / 09:50:37 KST**. 요청 시작 후 **7.236초**로 측정 구간 내부다.
- 클라이언트 종료 추정시각은 `00:50:42.104187 UTC`이며 앱 UTC는 그보다 **2.054초** 뒤였다.

## 제외 사유

- `measure_http.py`는 HTTP 200, `X-Spike` 헤더, 응답 본문의 marker를 모두 만족해야 `outcome=ok`로 기록한다.
- 이번 실행은 `/healthz/`의 실제 본문 `{"status": "ok"}`과 무관한 marker `healthz`를 전달해 `outcome=invalid_response`가 기록됐다.
- 서비스의 cold 재기동과 응답시간 자체는 관찰됐지만, 기존 정식 표본의 수용 조건과 동일한 검증 결과가 아니므로 **정식 5번째 표본으로 세지 않는다**.
- 다음 자연 종료 후 marker `ok`로 다시 1회 수집한다.

