# SP-10 Cloudflare Pages CI 전용 쓰기 경계

## 현재 적용된 GitHub 경계

- 저장소: `kjs83036/codygallery`의 공개 저장소, 보호된 `main`.
- Environment: `sp10-pages-probe` (2026-12-01 생성·REST 재조회 확인).
- 배포 브랜치는 **보호된 브랜치로만** 제한하고, `kjs83036`의 필수 승인자 규칙을 적용했다. 사용자가 직접 시작한 실행도 배포 작업 승인 전에는 환경 Secret을 받을 수 없다.
- [별도 배포 워크플로](../../.github/workflows/sp10-pages-gated-deploy.yml)는 **수동 실행만** 허용한다. `main`의 정확한 SHA에 대한 `sp10-synthetic-ci.yml`의 **성공한 push run** 및 필수 작업 2개의 success를 GitHub API에서 재조회한다.
- 해당 run의 `sp10-synthetic-candidate-<run_id>-<attempt>`를 다운로드해 manifest/바이트를 저장소 소스의 합성 고정 후보와 비교한다. 확인된 `index.html`·`catalog.json` 두 파일만 다음 작업으로 넘긴다.
- 승인 뒤에는 최신 원격 `main` HEAD가 검증 시작 SHA와 같은지 다시 확인한 다음 `codygallery-sp10-20261130a` **격리 실험 프로젝트만** 지정해 배포한다. AWS, 기존 Pages 프로젝트, 운영 DB 및 실제 제품은 대상으로 삼지 않는다.
- Environment Secret에는 `SP10_CLOUDFLARE_ACCOUNT_ID`와 `SP10_CLOUDFLARE_API_TOKEN` **2개**를 등록해 GitHub API에서 재확인했다. 실제 생성·등록·목록 조회는 [pages-ci-token-001](evidence/pages-ci-token-001/summary.md) 참고. 승인 후 실제 배포·원격 바이트 검증은 [pages-ci-deploy-001](evidence/pages-ci-deploy-001/summary.md)에서 **PASS**.

## Cloudflare 권한 경계의 한계와 적용 조건

Cloudflare의 `Pages Write`는 계정 단위 권한이며 프로젝트 생성·수정·삭제와 콘텐츠 배포까지 포함한다. 토큰에서 **단일 Pages 프로젝트에만** 쓰기를 강제하는 것이 현재 확인한 공식 권한 모델로는 불가능하다. 또한 계정 소유자나 기존 로그인 Wrangler 세션의 쓰기 권한은 GitHub Environment를 만들어도 그대로 남는다. 따라서 **CI 배포만 가능한 상태가 됐다고 판단하면 안 된다.**

2026-12-01 **발급 전** 계정 화면에서 사용자/계정 API 토큰이 모두 0개였음을 확인했다. 로컬 Wrangler OAuth는 `pages (write)` 권한을 보유하고, 같은 계정에 `codygallery-sp01`, `codygallery-sp04-20261130a`, `codygallery-sp10-20261130a`, `cg-sp10-bypass-1130`의 합성 실험 프로젝트 **4개**가 있다. 계정 토큰 작성 화면에는 `Developer Platform → Pages → Edit`가 있으나 리소스 필터는 전체 계정이며 개별 Pages 프로젝트 선택은 불가능했다. 당시 작성은 취소했으나 이후 동일 계정에 **최소 Pages Write 토큰 1개를 정식 생성**했다. 이 권한은 같은 계정의 다른 실험 프로젝트에도 적용될 수 있다.

2026-12-01 [토큰 등록 및 로컬 사용 검증](evidence/pages-ci-token-001/summary.md): `codygallery-sp10-github-actions-pages` 토큰을 `Pages Write` 정책 하나와 90일 만료(2027-03-01)로 발급하고, GitHub Environment Secret `SP10_CLOUDFLARE_API_TOKEN`에 저장했다. 기존 계정 ID Secret과 함께 2개 등록됨을 재조회했고 저장소 수준 Secret은 0개다. 해당 토큰을 통한 로컬 `wrangler pages project list` 종료 코드 0 **PASS**. 이는 **읽기/인증 smoke**이지 실제 CI 배포 성공이나 관리자의 provider 우회 차단을 뜻하지 않는다.

GitHub에는 이 브랜치를 `main`에 검토 가능한 형태로 반영하기 위해 [초안 PR #1](https://github.com/kjs83036/codygallery/pull/1)을 만들었다. 기존 P0 실험 브랜치 전체를 포함하므로 별도 검토와 필수 CI를 거친 뒤 병합 여부를 결정해야 한다.
후속 [PR 리뷰 게이트 001](evidence/pr-review-gate-001/summary.md)에서 최신 HEAD `87b37c4`의 변경 파일 **445개**, 필수 CI 두 작업 성공, `reviewDecision=REVIEW_REQUIRED`, `mergeStateStatus=BLOCKED`를 재확인했다. PR 설명의 이전 토큰 미발급 진술을 바로잡고 **Ready for review**로 전환했다. 제출된 리뷰·요청 검토자는 0건, GitHub collaborator에는 `kjs83036` 한 계정만 있으며, `main`은 승인 리뷰 1건을 관리자에게도 요구한다. 신규 검토자 권한 부여나 보호 규칙 변경 없이 임의 병합할 수 없다.

**2026-12-01 후속:** 사용자가 1인 개발용 규칙 조정을 명시적으로 지시했다. [PR 리뷰 게이트 002](evidence/pr-review-gate-002/summary.md)에서 `required_approving_review_count=1 → 0`만 PATCH하고 재조회했다. 두 required CI·strict·관리자 적용·강제 push/삭제 금지 및 `main.protected=true` 모두 유지. PR #1은 HEAD `debc493` 기준 필수 CI 성공 후 `mergeStateStatus=CLEAN`이므로 **리뷰 승인 차단 해소 PASS**. `main` 병합 및 실제 Pages CI 배포는 아직 NOT_RUN이다.

같은 검토에서 Environment 승인 대기 중 `main` 전진에 따른 구버전 배포 위험을 발견하여 **배포 직전 GitHub ref 재조회·SHA 불일치 중단**을 추가하고 로컬 SP-10 67/67 PASS를 확인했다. 고정 합성 콘텐츠만 다루므로 실운영 최신 안전 sequence·차단 URL·DB schema와 연결된 발행 게이트나 Cloudflare production 배포 결과의 원격 바이트 검사는 여전히 **NOT_RUN**이며, 서비스 공개 전에 별도로 닫아야 한다.

실제 권한 분리 시에는 다음을 확인한다.

1. 기존 Cloudflare 계정을 그대로 사용한다. 실험 프로젝트의 검증/증거 보존이 끝난 뒤 불필요한 프로젝트를 별도 범위에서 정리한다. 새 계정 생성은 현재 필수로 보지 않는다.
2. 계정 API 토큰의 `Pages Write` 한 개 권한 및 GitHub **Environment `sp10-pages-probe`의 Secret** 등록은 **완료**. 회수·회전 시에도 토큰 값을 로그, 대화, Git, 화면 기록에 남기지 않는다. 2027-03-01 만료 전 회전해야 한다.
3. 계정 소유자·로컬 Wrangler OAuth의 Pages Write는 개인 프로젝트 비상 복구 경로로 남는다. 사용자 합의에 따라 관리자 직접 배포 우회는 **위험 수용**으로 관리하고, 정상 운영에서는 필수 CI·승인형 배포를 사용한다. 기존 [provider 우회 FAIL](evidence/provider-bypass-001/summary.md)은 실험 사실로 보존하며 CI를 통한 변경만 기술적으로 강제할 수 있다고 주장하지 않는다. 관리자의 Pages Write 완전 차단은 **필수 공개 차단 조건이 아니다**([D-009](../../docs/DECISIONS.md)).
4. 최종 검증된 `main` **`e3ea6a7`**의 [push CI #46464784447](https://github.com/kjs83036/codygallery/actions/runs/46464784447) 성공과 [사용자 승인형 배포 #46464992801](https://github.com/kjs83036/codygallery/actions/runs/46464992801)의 두 작업 success를 확인했다. 기존 구 SHA 대기 실행 [#46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236)은 취소됐고 새 전용 Pages 배포만 실행했다.
5. [실제 원격 확인](evidence/pages-ci-deploy-001/summary.md): canonical·신규 배포 고유 주소의 두 파일 **20/20 바이트 일치 PASS**, 과거 고유 URL 두 곳도 **18/18 접근·바이트 일치**. 잘못된 자격증명이나 관리자 직접 공급자 변경 거부, 실제 안전 원장·차단 작품·schema 연동 등 provider 경계 잔여는 미검증이다.

## 현재 판정

- GitHub 계정 측 격리 Environment와 보호 브랜치·승인 규칙: **PASS** (실제 API 조회).
- GitHub CI run·아티팩트 검증 코드와 변경 범위 테스트: 로컬 **PASS**.
- Cloudflare Pages 계정 **쓰기 토큰** 발급·GitHub 환경 Secret 등록·해당 토큰의 로컬 Pages 목록 조회: **PASS**. 보호된 `main`의 성공한 push CI·승인된 [배포 #46464992801](https://github.com/kjs83036/codygallery/actions/runs/46464992801)와 공급자 실제 배포·원격 바이트 확인 **PASS**. 기존 `BLOCKED_USER_APPROVAL`은 해소됐다.
- 기존 계정 소유자·로컬 Wrangler의 Pages Write 경로는 유지하며 provider 우회 원격 재시험 **NOT_RUN**, 앞선 우회 **FAIL 유지**. **사용자가 위험 수용한 운영 예외**이므로 이 사실만으로 10-A를 차단하거나 권한 회수를 최우선 과제로 설정하지 않는다. 실제 제품의 안전 원장·배포/롤백 호환성 및 운영 검증 등 다른 미완료 조건 때문에 SP-10 전체는 **IN_PROGRESS**다.

참고: [Cloudflare CI Direct Upload](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/), [Pages 권한](https://developers.cloudflare.com/workers/authorization/workers/#cloudflare-pages), [GitHub 배포 환경](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
