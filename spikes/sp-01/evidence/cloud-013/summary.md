# cloud-013 Render instrumented 자연 cold #10 및 10회 통계

확인일: 2026-11-30 KST. cloud-012 이후 동일한 Render Free 서비스와 동일 계측 규칙으로 열 번째 정식 자연 cold 표본을 수집하고 사전 고정한 10회 시리즈를 완료했다.

## 자연 휴면 증거

- cloud-012 요청 이후 서비스 URL을 다시 호출하지 않고 유휴 상태를 유지했다.
- Render Application Logs에서 **11:25:48 KST / 02:25:48 UTC `Handling signal: term`** 및 master shutdown을 확인했다.
- 자연 종료 확인 뒤 `/healthz/`를 본문 marker `ok`로 1회 측정했다.

## 정식 cold 표본 #10

- 원시값: `render-natural-cold-10-instrumented.csv`.
- 클라이언트 시작: `2026-11-30T02:26:15.607962+00:00`.
- HTTP **200**, `outcome=ok`, 총 **12,339.12ms**.
- 같은 응답의 `X-Spike-Server-UTC`: `2026-11-30T02:26:30.371488+00:00`.
- Render Application Logs의 Gunicorn start: **02:26:23 UTC / 11:26:23 KST**.
- 클라이언트 종료 추정시각은 `02:26:27.947079 UTC`이며 앱 UTC는 그보다 **2.424초** 뒤였다.
- Gunicorn start는 클라이언트 요청 시작 **7.392초 후**이고 12.339초 요청 구간 내부다.
- 공급자 자연 종료 증거 + 클라이언트 `started_at_utc` + 같은 응답의 `server_utc` + 재기동 로그가 모두 있어 README 일반 수용 규칙을 충족한다.

## 정식 10회 통계

- 인정 표본(ms): 12,373.7528 / 12,363.7903 / 11,345.2101 / 12,370.3882 / 12,359.1019 / 12,703.6268 / 12,327.7968 / 12,337.2419 / 12,344.7735 / 12,339.1174.
- 정렬 기준 최소 **11,345.2101ms**, nearest-rank p50 **12,344.7735ms**, 평균 **12,286.4800ms**, nearest-rank p95 **12,703.6268ms**, 최대 **12,703.6268ms**.
- nearest-rank p95는 `ceil(0.95 × 10) = 10`번째 정렬값을 사용했다.
- **10/10 모두 10,000ms를 초과**했다. 따라서 SP-01 01-C의 실험 제안 `cold p95 ≤ 10초`는 **FAIL**이다.
- 이 판정은 Render Free 자연 휴면 `/healthz/` 복귀에 한정한다. SP-01 전체는 Neon 반복 통계·실제 DB 실패·01-E 잔여 검증이 남아 **IN_PROGRESS**다.
