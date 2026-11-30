# cloud-005 Render instrumented 자연 cold #3

확인일: 2026-11-30 KST. `X-Spike-Server-UTC`가 배포된 동일 Render Free 서비스에서 세 번째 정식 자연 cold 표본을 수집했다.

## 자연 휴면 증거

- cloud-004 요청 이후 서비스 URL을 다시 호출하지 않고 Render 대시보드만 확인했다.
- Render Events에는 00:09 수동 배포 이후 별도 수동 Suspend/Resume가 없었다.
- Application Logs에서 **00:43:54 KST / 15:43:54 UTC `Handling signal: term` 및 master shutdown**을 확인했다.

## 정식 cold 표본 #3

- 원시값: `render-natural-cold-03-instrumented.csv`.
- 클라이언트 시작: `2026-11-29T15:44:51.681623+00:00`.
- HTTP **200**, `outcome=ok`, 총 **11,345.21ms**.
- 같은 응답 `X-Spike-Server-UTC`: `2026-11-29T15:45:02.969580+00:00`.
- Gunicorn start: **15:44:57 UTC / 00:44:57 KST**.
- 클라이언트 종료 추정 시각은 15:45:03.026833 UTC로, 같은 응답 앱 UTC와 차이는 **0.057253초**였다. 이 동일 실행의 차이를 적용하면 Gunicorn start는 요청 시작 약 **5.376초 후**이며 요청 구간 내부다.
- 이번 실행에서는 서버/클라이언트 시계가 거의 동기화돼 있었다. cloud-003/004에서 관찰한 수초 단위 시계 오프셋이 고정값이 아님을 보여주므로, 각 cold 실행에서 같은 응답 `server_utc`를 보존하는 규칙을 유지한다.

## 현재 판정

- Render 자연 cold 정식 시리즈: **3/10**.
- 표본: 12,373.75ms / 12,363.79ms / 11,345.21ms.
- 현재 3개 모두 개별 10초 목표를 초과한다. 실제 cold 10회 이상 기준 전에는 nearest-rank p95 최종 판정을 하지 않는다.
- 동일 방식으로 정식 표본 **7개 이상**을 추가 수집한다.
