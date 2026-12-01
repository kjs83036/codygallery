# SP-04 — 독립 Cloudflare Worker + SQLite Durable Object 안전 게이트 후보

이 폴더는 기존 정적 Pages의 구 고유 배포 URL 제거 전파가 60초를 초과한 뒤, **무료 신규 합성 Worker**에서 요청마다 전역 단일 안전 상태를 확인하는 대안을 실험한다. 현재 Workers 공개 주소는 `https://cg-sp04-do-gate-1201.sktlrkan.workers.dev`이며, 실제 학생 데이터가 아닌 합성 HTML·JSON·SVG·sitemap만 반환한다. 기존 Pages 4개 및 AWS/Neon/Discord는 변경하지 않았다.

## 동작과 보호 경계

- [Cloudflare SQLite Durable Object 구현](src/worker.mjs)과 [순수 안전 정책](src/policy.mjs)을 분리했다. 최초 floor가 없으면 503, 합성 V1 공개 `generation=1` → 안전 차단 `generation=2` → 합성 안전 V2 `generation=3`으로 전환한다. 기존 상태를 갱신할 때 정확한 이전 세대와 다음 세대 +1을 요구하며 `v1` 재활성화는 거부한다.
- 공개 HTML/카탈로그/이미지/sitemap 모두 **매 요청** 같은 Durable Object에 안전 상태를 조회한다. 저장소 조회 실패·미등록 상태는 503(`no-store`), 알 수 없는 경로 404다. Worker 버전·미리보기 고유 URL은 [Wrangler 설정](wrangler.jsonc)의 `preview_urls:false`로 신규 생성하지 않도록 했다. 이를 과거 Pages URL의 폐기 증거로 해석하지 않는다.
- `POST /__control`은 Wrangler secret으로 설정한 임시 합성 Bearer 키가 있어야 가능하다. 키는 실험 실행 프로세스에서만 생성·사용하며 결과 파일에 값·해시를 기록하지 않는다. 실험 후 토큰은 기록하지 않았으므로 다시 제어하려면 **안전하게 토큰을 교체**해야 한다. 실제 운영용 인증·권한 분리·서명 원장/영구 floor는 구현하지 않았다.
- 기존 공용 static CDN 경로에 민감한 내용을 포함하면 오래된 Pages 고유 주소를 통한 재노출을 막을 수 없다. 제품 후보 구조는 **변하지 않는 안전한 정적 shell + 서비스 제어 Worker를 통한 동적 작품/이미지 API**이고, 민감한 원본을 직접 공개 객체·과거 HTML/JSON에 포함하지 않아야 한다. 이 구조는 아직 **PROPOSED**다.

## 실제 부분 검증

- [실행 이력/실패 및 최종 결과](evidence/summary.md): 최초 001의 안전 V2 검사기 오판 15/20 FAIL, 002의 토큰 회전 직후 403 FAIL을 모두 보존하고 003의 실제 차단/복구·rollback 거부 **6/6 PASS**, `t_verified - t0 = 11.906초`를 확인했다. 시간은 단일 실험 관측 경로에서의 전체 20회 GET 완료 기준이다.
- [후속 읽기 전용 검사기](verify_readonly.py)는 고정 `generation=5`·경로별 정확한 응답 SHA를 검증한다. 실제 Windows HTTPS 20/20 PASS(이후 해외 GitHub Runner 재검증은 별도 증거). 반복 요청에 query 없는 경로와 query nonce를 섞었다.
- [독립 GitHub Ubuntu Runner #46585880302](evidence/github-remote-001/summary.md)에서도 **DFW 20/20 PASS**, 안전 V2 정확 바이트·세대 5 검증을 완료했다. 별도 네트워크의 정상 안전 상태 조회 검증이지 동시 다지역 긴급 차단 60초 실측은 아니다.
- [단위 테스트](tests/policy.test.mjs) 및 [Python 검증](tests/test_cloud_rehearsal.py)은 안전 후퇴·경합·본문 SHA·세대/토큰 전파 지연을 확인한다. GitHub 필수 CI에도 추가했으며, [별도 Runner 수동 검증](../../../.github/workflows/sp04-do-gate-readonly.yml)은 읽기 전용이다.

## 불변 한계

Durable Object의 강한 일관성은 그 객체의 상태에 한정된다. 같은 Cloudflare 계정의 과거 데이터 복원/운영자 권한·구 코드 배포·직접 노출된 Pages 이전 버전과 정적 이미지 링크·Cloudflare 전체 장애·비밀값 분실에 대한 보장으로 확대할 수 없다. 특히 [SP-09 신뢰 하한 공동 롤백](../../sp-09/evidence/trust-domain-001/summary.md) 위험은 계속 남으며, 실제 독립 외부 불변 floor가 필요하다. 제안 60초 기준 충족 여부는 **이 신규 실험 경로에서만 부분 확인**했고, 기존 SP-04 원시 **80.469초 FAIL**과 P1 공개 보류는 유지한다.

참고: [Cloudflare Durable Objects Free/SQLite 한도](https://developers.cloudflare.com/durable-objects/platform/pricing/), [강한 일관성](https://developers.cloudflare.com/durable-objects/), [Worker 버전 URL 비활성화](https://developers.cloudflare.com/workers/versions-and-deployments/version-urls/). 무료 한도를 초과하면 요청이 거부될 수 있어 운영 사용량·성능 측정이 추가로 필요하다.
