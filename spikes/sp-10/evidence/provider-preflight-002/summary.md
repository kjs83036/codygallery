# SP-04/SP-10 공급자 REST 활성 배포·별칭 신원 확인 — read-only 002

- 실행: 2026-12-01 11:25 KST, GitHub Environment `sp10-pages-probe` 사용자 승인 후 [GitHub Actions #46559396901](https://github.com/kjs83036/codygallery/actions/runs/46559396901) 완료. 대상 코드는 보호된 `main`의 `1a10382f45d47de4ea70678927f7aad72767e903`. 공급자 API는 **GET만** 수행했고, 발행·삭제·캐시 purge·roll back은 실행하지 않았다.
- GitHub job의 최종 상태는 **`completed/failure` (exit code 2)**. 인증/HTTP 실패가 아니라 [`preflight.json`](preflight.json)의 보수적 안전 차단 `BLOCKED` (`historical_deployment_alias_or_unknown`)으로 종료했다. 마스킹된 원격 아티팩트 `sp10-provider-readonly-46559396901` (ID `15445012655`, GitHub 보관 digest `sha256:5d2e3762849a5abcf7401e1bb4fa9ff112d1571a73c7487578c7d063cca95d72`)를 내려받아 `project.json`·`deployments.json`·`historical.json`·`preflight.json` 네 파일의 비밀 제외 필드만 저장했다.

## 공급자 실증 결과

- [`project.json`](project.json): 전용 `codygallery-sp10-20261130a`의 `canonical_deployment.id`와 `latest_deployment.id`가 **모두 `23f0d23b-7bd3-4e60-8314-292ef74cc9e3`**. 기본 `pages.dev` 도메인도 기존 대상과 일치. 현재 활성 production의 독립 공급자 신원 **PASS**.
- [`deployments.json`](deployments.json): Production 목록은 **총 3건**, 최신 `23f0d23b`의 source `e3ea6a7`, 과거 `8c70d695`·`1c5eac80`의 source `d01a4aa`. 고유 호스트/branch/main/환경 모두 기존 인벤토리와 일치 **PASS**.
- [`historical.json`](historical.json): 과거 두 배포의 전체 UUID/production/고유 URL은 일치했지만 두 배포 모두 `aliases: null`이다. Cloudflare API 규격상 `aliases`는 `Array<string> | null`일 수 있다. **null이 활성 alias가 0개라는 증명은 아니므로** 기존 `aliases=[]` 삭제 후보 요구사항을 소급 완화하지 않고 **BLOCKED**를 유지한다. [공급자 Deployment API 스키마](https://developers.cloudflare.com/api/typescript/resources/pages/subresources/projects/subresources/deployments/)와 [Preview 배포/alias 설명](https://developers.cloudflare.com/pages/configuration/preview-deployments/) 참조.
- [원격 읽기 전용 재검증](remote-history/summary.json): canonical 두 경로 `3회 × 2 = 6/6` HTTP 200·정확한 바이트 **PASS**, 과거 두 고유 주소의 두 경로 `3회 × 2 × 2 = 12/12` 여전히 HTTP 200. 제거 성공 조건 **0/12**, 전체 게이트 **6/18 FAIL**. 원시 HTTP 상태·digest는 [`responses.csv`](remote-history/responses.csv)에 보존한다.
- `delete_executed=false`, `deletion_approved=false`. 관리자 직접 Pages Write 우회 FAIL 및 운영 공개 보류 유지. 위 결과는 해당 실행 시점의 공급자/네트워크 사실이며 이후 배포 경합이 없음을 영구 보증하지 않는다.

## 다음 진입 조건

- 과거 두 배포의 nullable alias가 실제로 별칭 미연결인지 Cloudflare의 별도 조회/대시보드/실측으로 독립 확인한다. 다른 alias가 있거나 정보가 불충분하면 계속 차단한다. `null`을 빈 배열로 조용히 변환하지 않는다.
- 실제 삭제 전에는 공급자 `canonical_deployment`·전체 목록·alias를 같은 작업 구간에서 다시 확인하고, 안전 차단·복귀 정책, `t0`/`t_block`/`t_verified`, 별도 네트워크/PoP 검증을 준비해야 한다. **기존 실험 증거용 배포는 여전히 삭제/강제 차단하지 않는다.**
