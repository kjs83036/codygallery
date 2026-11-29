# cloud-006 Render instrumented 자연 cold #4

확인일: 2026-11-30 KST. cloud-005 이후 동일한 Render Free 서비스와 `X-Spike-Server-UTC` 계측으로 네 번째 정식 자연 cold 표본을 수집했다.

## 자연 휴면 증거

- 세 번째 표본 이후 서비스 URL을 호출하지 않고 Render Application Logs만 관찰했다.
- 로그에서 **01:00:02 KST / 16:00:02 UTC `Handling signal: term`** 및 master shutdown을 확인했다.
- 자연 유휴 종료를 확인한 뒤 `/healthz/`를 1회만 측정했다.

## 정식 cold 표본 #4

- 원시값: `render-natural-cold-04-instrumented.csv`.
- 클라이언트 시작: `2026-11-29T16:00:44.630781+00:00`.
- HTTP **200**, `outcome=ok`, 총 **12,370.39ms**.
- 같은 응답의 `X-Spike-Server-UTC`: `2026-11-29T16:00:57.014295+00:00`.
- Render Application Logs의 Gunicorn start: **16:00:50 UTC / 01:00:50 KST**.
- 클라이언트 종료 추정시각은 `16:00:57.001169 UTC`이며 앱 UTC와 차이는 **0.013초**다.
- Gunicorn start는 클라이언트 요청 시작 **5.369초 후**이고 12.370초 요청 구간 내부다.
- 공급자 자연 종료 증거 + 클라이언트 `started_at_utc` + 같은 응답의 `server_utc` + 재기동 로그가 모두 있어 README 일반 수용 규칙을 충족한다.

## 현재 판정

- Render 자연 cold 정식 시리즈: **4/10**.
- 표본: 12,373.75ms / 12,363.79ms / 11,345.21ms / **12,370.39ms**.
- 4/4 모두 개별 10초 목표를 초과했다. 10회 이상 전에는 nearest-rank p95 최종 판정을 하지 않는다.
- 동일 방식으로 정식 표본 **6개 이상**을 추가 수집해야 한다.
