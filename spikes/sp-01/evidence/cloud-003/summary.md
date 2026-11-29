# cloud-003 Render 서버 시계 상관 보강

확인일: 2026-11-30 KST. 목적은 cloud-002의 Render 자연 휴면 후보 #2에서 공급자 Gunicorn 로그 시각이 클라이언트 `started_at_utc`보다 약 3.98초 앞서 보인 문제를 해소하고, 이후 정식 cold 표본에 사용할 서버 시계 증거를 검증하는 것이다.

## 계측 배포

- 커밋 `2c42c58`은 Django 응답에 `X-Spike-Server-UTC`를 추가하고 `measure_http.py` 및 DB 매트릭스 CSV에 `server_utc`를 저장하도록 보강했다.
- GitHub push만으로 기존 Render 서비스가 자동 배포되지는 않았다. Dashboard의 Manual Deploy > Deploy latest commit으로 `2c42c58`을 배포했다.
- Render Application Logs: 00:09:17 KST 배포 시작, Gunicorn `[2026-11-29 15:09:21 +0000]` 시작, 00:09:28 KST 서비스 live. Source는 `2c42c58`이었다.

## 실제 응답 검증

- 배포 후 `/healthz/` 응답은 HTTP 200, `X-Spike: codygallery-sp01`, `X-Spike-Server-UTC`를 반환했다.
- `render-instrumented-warm.csv` 3/3에서 `server_utc`가 저장됐다. 응답시간은 약 204~236ms였다.
- `render-server-clock-calibration.csv` 5/5에서 앱 UTC는 클라이언트 요청 시작 UTC보다 **9.020~9.126초 뒤**였다.
- 같은 응답의 HTTP `Date`와 `X-Spike-Server-UTC` 차이는 절대값 **0.791초 이하**였다. 따라서 이전 cloud-002에서 관찰한 HTTP `Date` 지연은 앱/컨테이너 시계 오프셋을 추적하는 유효한 보조 증거로 본다.
- Render Application Logs의 Gunicorn 메시지는 자체 UTC 타임스탬프를 포함하고 대시보드 KST 표시와 일치한다. HTTP `Date`↔앱 UTC는 직접 검증했고, Gunicorn 로그가 같은 서버 시계 영역이라는 해석은 이 UTC/KST 일치와 같은 서비스 런타임이라는 점으로 강하게 뒷받침된다.

## cloud-002 후보 #2 재판정

- 후보 #2 클라이언트 시작: `2026-11-29T14:59:30.978016+00:00`.
- Render Gunicorn start 로그: `2026-11-29 14:59:27 +0000`.
- 당시 warm HTTP `Date`는 로컬 UTC보다 약 8.9~9.8초 뒤였고, cloud-003에서 앱 UTC와 HTTP `Date`가 같은 시계 영역임을 직접 확인했다.
- 약 9초의 서버 시계 오프셋을 적용하면 Gunicorn start의 클라이언트 시계 대응 시각은 대략 14:59:36 UTC이며, 측정 요청 시작 후 약 5초 뒤로 물리적으로 일관된다.
- 이 요청 이전에 23:57:28 KST 자연 종료를 확인했고 별도 수동 재개 이벤트가 없었다. README의 계측 전 전환 예외 기준을 충족하므로 후보 #2는 **정식 Render 자연 cold 표본 1/10**으로 승격한다.
- 후보 #1은 응답 12,436.95ms와 자연 종료/재기동은 있으나 정확한 클라이언트 시작 UTC가 없어 정식 시리즈에는 포함하지 않는다.

## 현재 판정

- Render 자연 cold 정식 시리즈: **1/10**.
- 표본 #1: 12,373.75ms, HTTP 200. 개별 표본은 10초 목표를 초과했다.
- n=1이므로 nearest-rank p95 최종 판정은 하지 않는다. 같은 계측 방식으로 9개 이상 추가 표본이 필요하다.
- 다음 표본은 공급자 자연 종료 확인 후 `measure_http.py --count 1`로 수집하고 `started_at_utc`, `server_utc`, 공급자 Gunicorn 로그를 함께 보존한다.
