# SP-04 이전 배포 삭제 상태의 GitHub 독립 재검증 (2026-12-01)

- [GitHub Actions #46598070174](https://github.com/kjs83036/codygallery/actions/runs/46598070174) `main f55a7b3`에서 `completed/success`. `sp04-cdn-readonly-cross-vantage.yml`의 지정된 합성 Pages URL만 공개 HTTPS GET으로 확인했다.
- [원시 HTTPS CSV](remote-cdn/sp04-independent-vantage-46598070174-1/responses.csv) · [요약 JSON](remote-cdn/sp04-independent-vantage-46598070174-1/responses.summary.json)에서 배포 당시 CRLF 정확 바이트 조건으로 **60/60 PASS**. 신규 합성 `codygallery-sp04-1201safe`의 안전 V2 및 기존 V1 삭제 경로를 재검증했다.
- 읽기 전용 GET만 실행했으며 Cloudflare Pages/Worker 삭제·배포·purge·캐시 제어는 없다. 최초 실제 삭제 계측 **80.469초/제안 최대 60초 FAIL** 및 기존 보존 Pages `aliases:null` **BLOCKED**는 그대로다. 여러 지역의 *같은 차단 시점* 관측 및 CDN 전역 캐시 HIT/MISS는 **NOT_RUN**, SP-04 전체 `IN_PROGRESS`.
