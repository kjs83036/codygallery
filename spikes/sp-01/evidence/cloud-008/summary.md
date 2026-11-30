# cloud-008 Render instrumented 자연 cold #5

확인일: 2026-11-30 KST. cloud-007의 marker 인자 오류 실행을 정식 시리즈에서 제외한 뒤, 동일한 Render Free 서비스가 다시 자연 종료한 것을 확인하고 다섯 번째 정식 자연 cold 표본을 수집했다.

## 자연 휴면 증거

- cloud-007 요청 이후 서비스 URL을 다시 호출하지 않고 유휴 상태를 유지했다.
- Render Application Logs에서 **10:05:44 KST / 01:05:44 UTC `Handling signal: term`** 및 master shutdown을 확인했다.
- 자연 종료 확인 후 `/healthz/`를 올바른 본문 marker `ok`로 1회만 측정했다.

## 정식 cold 표본 #5

- 원시값: `render-natural-cold-05-instrumented.csv`.
- 클라이언트 시작: `2026-11-30T01:05:56.586428+00:00`.
- HTTP **200**, `outcome=ok`, 총 **12,359.10ms**.
- 같은 응답의 `X-Spike-Server-UTC`: `2026-11-30T01:06:11.059080+00:00`.
- Render Application Logs의 Gunicorn start: **01:06:04 UTC / 10:06:04 KST**.
- 클라이언트 종료 추정시각은 `01:06:08.945530 UTC`이며 앱 UTC는 그보다 **2.114초** 뒤였다.
- Gunicorn start는 클라이언트 요청 시작 **7.414초 후**이고 12.359초 요청 구간 내부다.
- 공급자 자연 종료 증거 + 클라이언트 `started_at_utc` + 같은 응답의 `server_utc` + 재기동 로그가 모두 있어 README 일반 수용 규칙을 충족한다.

## 현재 판정

- Render 자연 cold 정식 시리즈: **5/10**.
- 표본: 12,373.75ms / 12,363.79ms / 11,345.21ms / 12,370.39ms / **12,359.10ms**.
- 5/5 모두 개별 10초 목표를 초과했다. 10회 이상 전에는 nearest-rank p95 최종 판정을 하지 않는다.
- 동일 방식으로 정식 표본 **5개 이상**을 추가 수집해야 한다.

