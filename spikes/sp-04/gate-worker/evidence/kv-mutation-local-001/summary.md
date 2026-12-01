# SP-04 무료 KV 이미지 변경의 안전 세대·긴급 차단 계약 (2026-12-01~02 KST)

- [PR #47](https://github.com/kjs83036/codygallery/pull/47) 병합. [변이 로직](../../src/media-mutation.mjs)은 DO blocked+pending 예약을 먼저 원자 기록, 세대별 catalog/g-N.json·불변 images/g-N/SHA.webp로 업로드·삭제를 수행한 다음 DO 목록 SHA·v2 세대를 원자 게시. 미디어 GET은 DO manifest·현재 세대와 KV 원문 SHA 대조; 오류·변조·경합 시 fail-closed 503.
- 독립 QA가 구 버전에서 실제 재현한 **3개 결함**(기존 KV 이미지 + DO manifest 부재의 DELETE 404/GET 200, v2+pending GET 200, 동일 세대 KV 카탈로그 재삽입+stale SHA 이미지 GET 200)을 **각각 503으로 거부하도록 수정·재재현 PASS**. pending writer 중 긴급 삭제가 선점하면 `202 emergency_blocked`로 DO 차단하고 옛 writer는 409로 게시 거부. `202`는 **공개 차단 접수**이며 물리 이미지 삭제 성공이 아니다.
- 모의 DO/KV 및 실제 127.0.0.1 HTTP를 포함한 Worker Node **39 PASS**, safe-shell Node **14 PASS**, `node --check`와 Git diff 공백 검사 PASS. 일시적 KV 429·쓰기/삭제/발행 예외 시 blocked+pending 유지; 자동 복구/GC는 미구현.
- **NOT_RUN:** 현재 Cloudflare 계정에서 추가 청구 없이 KV Free namespace 실생성/바인딩·Cloudflare 실제 DO 런타임·일별 쓰기/총량 상한·원격 업로드/삭제 및 60초 다지역 동일 t0·브라우저 실증. 이전 Pages 배포 고유 URL에 대한 **t0+80.469초/제안 60초 FAIL**과 `aliases:null` 삭제 차단은 유지. D-010 우선 후보 `PROPOSED`, R2 `BLOCKED_ACCOUNT_SUBSCRIPTION`.

판정: **모의 안전 이미지 쓰기/차단 결함 회귀 PASS / 실제 60초 긴급 삭제 NOT_RUN/과거 FAIL 유지 / SP-04 IN_PROGRESS**.
