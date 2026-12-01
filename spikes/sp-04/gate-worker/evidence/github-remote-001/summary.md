# SP-04 무료 Worker 안전 V2 — 독립 GitHub Runner 공개 GET (2026-12-01)

- [GitHub Actions #46585880302](https://github.com/kjs83036/codygallery/actions/runs/46585880302)는 보호된 `main` `d69dffe4d65214529b25e984a12ba76eb2430c16`에서 `completed/success`로 종료했다. GitHub Ubuntu 별도 실행기에서 신규 격리 `cg-sp04-do-gate-1201`의 HTTPS GET만 수행했다.
- [원시 HTTPS 20건 결과](sp04-gate-remote-46585880302-1/result.json): Cloudflare `CF-Ray` 지역은 **DFW 20건**, 네 경로 각 5회 **20/20 HTTP 200·안전 V2 정확 SHA/본문 검증 PASS**, 모든 응답의 안전 세대가 **5**로 일치하며 구 V1 marker 재노출 관측 0건이다. 인증된 제어 변경·배포·삭제는 수행하지 않았다.
- 이는 **실제 별도 Runner에서 안전 상태 조회가 성공했다**는 확인이며, 여러 PoP에서 차단 순간부터 동시 관찰한 60초 SLA 검증이 아니다. 기존 정적 Pages 삭제의 **80.469초/60초 FAIL**과 기존 SP-10 보존 Pages의 `aliases:null` 제거 **BLOCKED**는 그대로다. Cloudflare 전체 중단, 운영 원장·영구 오프호스트 floor·실제 제품 데이터는 NOT_RUN이다.
