# SP-04 합성 비공개 카탈로그 → 카드 UI 연결 (2026-12-01 KST)

- **구현:** 기존 `safe-shell/public`의 네 파일 수와 기본 `/api/catalog` 동작을 유지하면서 합성 검증용 `/?private-media=1`에서만 `/api/media/catalog`을 조회한다. 공개 shell 파일에는 작품 데이터·이미지 바이트를 추가하지 않았다. API 응답의 정확한 `generation`/`items` 구조, 카드 ID·제목·HTTPS 합성 URL·동일 오리진 `/api/media/images/<id>.webp`를 검증한 뒤 기존 새 탭·텍스트 DOM 렌더러를 사용한다.
- **안전 확인:** 매 조회는 `no-store`이며, 스키마 오류·잘못된 이미지 경로·중복 ID·503에서 이전 카드가 남지 않는다. 기존 정적 안전 shell의 조회 주기와 focus/복귀 재검증을 재사용한다. Worker 내부 R2 후보는 매 요청 DO 상태와 이미지 해시를 재검증하도록 기존 구현을 유지했다.
- **검증:** `node --test spikes/sp-04/safe-shell/tests/safe-shell.test.mjs` **14 PASS**, `node --test spikes/sp-04/gate-worker/tests/private-media*.test.mjs` **9 PASS**, `git diff --check` PASS. 기존 11개 shell 회귀도 모두 통과했다. 실제 브라우저 DOM·Cloudflare 신규 배포는 `NOT_RUN`.
- **실제 R2 차단:** Cloudflare 계정의 R2 화면을 Edge에서 확인한 결과 **R2 시작/구독 추가**가 표시됐다. 무료 사용량 초과 시 사용량 기반 과금·자동 갱신되는 구독이며 현재 계정에서 버킷을 사용할 수 없다. 카드·유료 전환 금지 경계 때문에 활성화/버킷 생성은 `BLOCKED_ACCOUNT_SUBSCRIPTION`, 실제 바인딩·업로드·삭제·제품 E2E는 `NOT_RUN`이다. 공개 안전 DO 세대·과거 Pages 증거는 변경하지 않았다. SP-04 전체 `IN_PROGRESS`, 기존 삭제 전파 80.469초/60초 FAIL과 SP-09 외부 안전 floor GAP 유지.
