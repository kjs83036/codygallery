# cloud-014 Neon scale-to-zero 반복 통계

확인일: 2026-11-30 KST. cloud-002에서 확보한 Neon scale-to-zero 복귀 2회에 동일한 Render Free 서비스의 `/readyz/` 계측 3회를 추가해 총 5회 반복 표본을 확보했다. 추가 3회는 Render 자체 15분 휴면 전에 실행해 Render cold와 Neon 복귀 지연이 섞이지 않도록 했다.

## 추가 표본 3~5

- 표본 3: `2026-11-30T02:32:23.799664+00:00`, HTTP 200, 총 **3,221.84ms**, `Server-Timing: db;dur=2988.09`. Neon System operations의 **11:32 KST Start compute(408ms)**와 대응한다.
- 표본 4: `2026-11-30T02:38:37.507079+00:00`, HTTP 200, 총 **2,609.75ms**, `Server-Timing: db;dur=2375.56`. **11:37 Suspend compute(238ms) → 11:38 Start compute(481ms)**와 대응한다.
- 표본 5: `2026-11-30T02:44:53.512809+00:00`, HTTP 200, 총 **2,595.31ms**, `Server-Timing: db;dur=2341.83`. **11:44 Suspend compute(635ms) → 11:44 Start compute(467ms)**와 대응한다.
- 원시값은 `neon-scale-to-zero-03.csv`~`neon-scale-to-zero-05.csv`, 공급자 관찰은 `provider-observations.csv`에 보존한다.

## 5회 반복 통계

- cloud-002의 앞선 2회와 합친 총 응답시간(ms): 3258.7358 / 3232.0583 / 3221.8447 / 2609.7489 / 2595.3135.
- 5/5 HTTP 200, `outcome=ok`.
- nearest-rank p50 **3,221.84ms**, 평균 **2,983.54ms**, nearest-rank p95 **3,258.74ms**, 최소 **2,595.31ms**, 최대 **3,258.74ms**.
- DB `Server-Timing`은 p50 **2,970.53ms**, 평균 **2,739.08ms**, p95 **3,019.37ms**, 최소 **2,341.83ms**, 최대 **3,019.37ms**.
- 이 5회는 Neon scale-to-zero 복귀 반복 관찰로 충분한 탐색 통계를 제공하지만, 장기 SLA나 별도 합격 기준을 의미하지 않는다. SP-01의 01-C 10초 기준은 Render 자연 cold에 대해 별도로 판정한 값이다.

## 현재 판정

- Neon scale-to-zero 반복 통계 확보는 완료한다.
- 실제 DB 불가 상태에서의 01-D 검증과 01-E의 이미지·백업·예약 실행·격리 및 경보/한도 실증은 계속 남아 있다.
