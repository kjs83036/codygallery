# cloud-012 Render instrumented 자연 cold #9

확인일: 2026-11-30 KST. cloud-011 이후 동일한 Render Free 서비스와 동일 계측 규칙으로 아홉 번째 정식 자연 cold 표본을 수집했다.

## 자연 휴면 증거

- cloud-011 요청 이후 서비스 URL을 다시 호출하지 않고 유휴 상태를 유지했다.
- Render Application Logs에서 **11:09:49 KST / 02:09:49 UTC `Handling signal: term`** 및 master shutdown을 확인했다.
- 자연 종료 확인 뒤 `/healthz/`를 본문 marker `ok`로 1회 측정했다.

## 정식 cold 표본 #9

- 원시값: `render-natural-cold-09-instrumented.csv`.
- 클라이언트 시작: `2026-11-30T02:10:33.545967+00:00`.
- HTTP **200**, `outcome=ok`, 총 **12,344.77ms**.
- 같은 응답의 `X-Spike-Server-UTC`: `2026-11-30T02:10:48.249701+00:00`.
- Render Application Logs의 Gunicorn start: **02:10:41 UTC / 11:10:41 KST**.
- 클라이언트 종료 추정시각은 `02:10:45.890741 UTC`이며 앱 UTC는 그보다 **2.359초** 뒤였다.
- Gunicorn start는 클라이언트 요청 시작 **7.454초 후**이고 12.345초 요청 구간 내부다.
- 공급자 자연 종료 증거 + 클라이언트 `started_at_utc` + 같은 응답의 `server_utc` + 재기동 로그가 모두 있어 README 일반 수용 규칙을 충족한다.

## 현재 판정

- Render 자연 cold 정식 시리즈: **9/10**.
- 표본: 12,373.75ms / 12,363.79ms / 11,345.21ms / 12,370.39ms / 12,359.10ms / 12,703.63ms / 12,327.80ms / 12,337.24ms / **12,344.77ms**.
- 9/9 모두 개별 10초 목표를 초과했다. 10회 이상 전에는 nearest-rank p95 최종 판정을 하지 않는다.
- 동일 방식으로 정식 표본 **1개 이상**을 추가 수집해야 한다.
