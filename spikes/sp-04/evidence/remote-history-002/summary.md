# remote-history-002 — 기존 Cloudflare Pages 응답 읽기 전용 진단

- 관측: 2026-11-30 KST, `remote_history_probe.py`를 **기존 SP-01 합성 배포 3개 URL × 2개 경로 × 5회**, 총 **30회** 요청에 실행.
- [원시 응답 CSV](responses.csv): 모든 조회 HTTP **200**, 네트워크 오류 **0**, 각 역할·경로의 5회 SHA는 동일. query 없는 요청과 고유 query nonce 요청을 섞었다.
- `previous` 고유 배포의 `/gallery/` **5/5 HTTP 200**이며, `then_current` 고유 배포의 같은 경로도 **5/5 HTTP 200**이었다. 이전 배포를 새 배포가 자동으로 대체하거나 무효화하지 않았음을 확인한 읽기 전용 관측이다.
- **주의할 잘못된 정적 fallback:** `previous`의 `/images/card.svg` **5/5 HTTP 200**이지만 `Content-Type: text/html`로 정적 이미지가 아니라 이전 HTML fallback을 반환했다. 신규 200 성공만으로 삭제된 이미지가 없다고 판정하면 안 된다.
- 관측 경로의 `Cache-Control`은 `public, max-age=0, must-revalidate`였고 `cf-cache-status`는 빈 값이었다. **CDN hit/miss를 실제 재현했다고 주장할 수 없다.** Cache-Control 응답 헤더만 확인했다.
- 첫 실행 [remote-history-001](../remote-history-001/responses.csv)은 응답 헤더 키 대소문자를 보정하지 않아 cache/content-type 값이 공백으로 기록되었다. HTTP status·SHA 검사에는 영향 없었지만, 002에서 헤더 처리 수정을 재검증했다. 원본 001을 삭제하지 않고 보존한다.
- **안전 경계:** 기존 Cloudflare 프로젝트·과거 배포·계정 설정에 수정, 발행, 삭제, purge를 수행하지 않았다. URL 3개×경로 2개는 기록된 합성 경로에 한정되며 실서비스 전체 경로 목록이 아니다.
- **판정:** SP-04 04-C의 **과거 고유 배포 경로 잔존 위험 CONFIRMED**. 삭제 후 차단·캐시 무효화·브라우저 신규/웜·독립 네트워크·이미지/JSON·예외 처리 전체는 **NOT_RUN**. 별도 테스트 배포 관리 인증이 없어 04-A~F 클라우드 종합 시험 **BLOCKED_AUTH**.
