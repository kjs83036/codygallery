# cloud-004 Render instrumented 자연 cold #2

확인일: 2026-11-30 KST. cloud-003 이후 동일한 Render Free 서비스와 `X-Spike-Server-UTC` 계측을 사용해 두 번째 정식 자연 cold 표본을 수집했다.

## 자연 휴면 증거

- 마지막 계측 요청 이후 서비스 URL을 호출하지 않고 Render Application Logs만 관찰했다.
- 로그에서 **00:26:38 KST / 15:26:38 UTC `Handling signal: term`**, 00:26:39 KST master shutdown을 확인했다.
- 별도 수동 Suspend/Resume 또는 재배포 없이 자연 유휴 종료가 발생한 뒤에만 `/healthz/`를 1회 요청했다.

## 정식 cold 표본 #2

- 원시값: `render-natural-cold-02-instrumented.csv`.
- 클라이언트 시작: `2026-11-29T15:28:51.626399+00:00`.
- HTTP **200**, `outcome=ok`, 총 **12,363.79ms**.
- 같은 응답의 `X-Spike-Server-UTC`: `2026-11-29T15:28:54.723911+00:00`.
- Render Application Logs의 Gunicorn start: **15:28:48 UTC / 00:28:48 KST**.
- 클라이언트 종료 추정 시각은 15:29:03.990189 UTC이고, 같은 응답의 앱 UTC와 비교한 서버 시계 지연은 **9.266278초**였다.
- 이 동일 실행의 시계차를 Gunicorn start에 적용하면 클라이언트 시계 대응 시각은 약 **15:28:57.266 UTC**, 요청 시작 약 **5.640초 후**이며 12.364초 요청 구간 내부다.
- 따라서 공급자 자연 종료 증거 + 클라이언트 `started_at_utc` + 같은 실행의 `server_utc` + 재기동 로그를 모두 갖춰 README의 일반 수용 규칙을 충족한다.

## 현재 판정

- Render 자연 cold 정식 시리즈: **2/10**.
- 표본 #1: 12,373.75ms (cloud-002 #2, cloud-003 전환 예외로 인정).
- 표본 #2: 12,363.79ms (본 실행, fully instrumented).
- 두 개별 표본 모두 10초 목표를 초과했다. 그러나 사전 기준은 실제 cold 10회 이상이므로 nearest-rank p95 최종 판정은 계속 보류한다.
- 동일 방식으로 정식 표본 **8개 이상**을 추가 수집해야 한다.
