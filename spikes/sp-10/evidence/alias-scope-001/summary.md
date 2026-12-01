# SP-04/SP-10 Pages 별칭 경로 독립 검사 (2026-12-01)

- **목적:** 공급자 deployment API의 과거 Production `aliases:null`에 대한 단일 해석을 반복하지 않고, 다른 읽기 경로인 인증된 Wrangler CLI로 Preview 분기 배포 존재 여부 및 프로젝트 도메인 연결 여부를 검증한다. 기존 증거 프로젝트의 삭제·강제 차단은 금지한다.
- **실제 실행:** `npx --no-install wrangler pages deployment list --project-name codygallery-sp10-20261130a --environment production --json`, `--environment preview --json`, `wrangler pages project list --json`. 모두 읽기 전용 요청만 했으며 계정의 다른 프로젝트 이름은 결과 파일에 저장하지 않았다.
- **원시 관찰:** Production 배포는 기존 고정 ID 세 건 `23f0d23b`(source `e3ea6a7`), `8c70d695`·`1c5eac80`(source `d01a4aa`), 환경/분기 `Production/main` 및 URL이 이전 기록과 일치했다. Preview 목록은 **빈 배열 `[]` (0건)**. 프로젝트 목록의 전용 프로젝트 도메인은 **`codygallery-sp10-20261130a.pages.dev` 하나**였고, 별도 사용자 설정 도메인은 없었다.
- [직접 실행 결과](result.json): **`PASS_SCOPE_ONLY`**, `preview_count=0`, 세 Production 배포 ID·source 일치·프로젝트 도메인 일치. **`alias_null_interpretation=UNVERIFIED`**, `delete_executed=false`, `deletion_approved=false`.
- [구현](../../provider_alias_scope_audit.py)은 CLI 실패·목록/고유 배포 변경·등록된 Preview·변경된 프로젝트 도메인·기준 source 변조를 거부한다. **Preview 및 사용자 설정 도메인 경로의 부재 확인에만 해당**하며, Cloudflare API `aliases:null`을 `[]`로 정규화하지 않고 기존 삭제 전 사전 게이트 `BLOCKED`를 그대로 유지한다.
- 공식 문서: [Preview 배포는 분기 alias를 생성하며 고유 배포 주소는 삭제 전까지 유지](https://developers.cloudflare.com/pages/configuration/preview-deployments/), [Direct Upload의 Preview 분기 alias](https://developers.cloudflare.com/pages/get-started/direct-upload/), [Pages API의 `aliases: Array<string> | null`](https://developers.cloudflare.com/api/typescript/resources/pages/).

## 미해제 조건

- 과거 두 Production 배포의 모든 가능한 별칭 부재는 아직 확증하지 못했다. CLI Preview 0건은 강한 교차 증거지만, 배포 중간 경합·과거 `aliases:null` 의미·외부 독립 DNS 영역/타 PoP 증명까지 완료하지 않는다.
- 실제 삭제는 별도 원장/발행 정지·공급자 최신 시점 재조회·롤백 안전성·`t0` 및 정확 바이트/HTTP·타 PoP 검증을 만족하기 전 **NOT_RUN/BLOCKED**다. 기존 [공급자 이중 GET #46563158296](../provider-preflight-004/summary.md)은 그 시점의 Production 신원을 확인했으며, 이번 CLI 읽기와 원자적으로 연결된 트랜잭션은 아니다.
