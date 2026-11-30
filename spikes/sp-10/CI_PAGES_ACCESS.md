# SP-10 Cloudflare Pages CI 전용 쓰기 경계

## 현재 적용된 GitHub 경계

- 저장소: `kjs83036/codygallery`의 공개 저장소, 보호된 `main`.
- Environment: `sp10-pages-probe` (2026-12-01 생성·REST 재조회 확인).
- 배포 브랜치는 **보호된 브랜치로만** 제한하고, `kjs83036`의 필수 승인자 규칙을 적용했다. 사용자가 직접 시작한 실행도 배포 작업 승인 전에는 환경 Secret을 받을 수 없다.
- [별도 배포 워크플로](../../.github/workflows/sp10-pages-gated-deploy.yml)는 **수동 실행만** 허용한다. `main`의 정확한 SHA에 대한 `sp10-synthetic-ci.yml`의 **성공한 push run** 및 필수 작업 2개의 success를 GitHub API에서 재조회한다.
- 해당 run의 `sp10-synthetic-candidate-<run_id>-<attempt>`를 다운로드해 manifest/바이트를 저장소 소스의 합성 고정 후보와 비교한다. 확인된 `index.html`·`catalog.json` 두 파일만 다음 작업으로 넘긴다.
- 승인 뒤에는 `codygallery-sp10-20261130a` **격리 실험 프로젝트만** 지정해 배포한다. AWS, 기존 Pages 프로젝트, 운영 DB 및 실제 제품은 대상으로 삼지 않는다.
- Environment Secret에는 비밀이 아닌 `SP10_CLOUDFLARE_ACCOUNT_ID`만 등록했고 GitHub API 조회로 확인했다. 배포 토큰 `SP10_CLOUDFLARE_API_TOKEN`은 **없다**. 외부 Pages 업로드는 아직 `NOT_RUN`.

## Cloudflare 권한 경계의 한계와 적용 조건

Cloudflare의 `Pages Write`는 계정 단위 권한이며 프로젝트 생성·수정·삭제와 콘텐츠 배포까지 포함한다. 토큰에서 **단일 Pages 프로젝트에만** 쓰기를 강제하는 것이 현재 확인한 공식 권한 모델로는 불가능하다. 또한 계정 소유자나 기존 로그인 Wrangler 세션의 쓰기 권한은 GitHub Environment를 만들어도 그대로 남는다. 따라서 **CI 배포만 가능한 상태가 됐다고 판단하면 안 된다.**

2026-12-01 계정 화면에서 사용자/계정 API 토큰이 모두 **0개**임을 확인했다. 로컬 Wrangler OAuth는 `pages (write)` 권한을 보유하고, 같은 계정에 `codygallery-sp01`, `codygallery-sp04-20261130a`, `codygallery-sp10-20261130a`, `cg-sp10-bypass-1130`의 합성 실험 프로젝트 **4개**가 있다. Cloudflare의 새 계정 토큰 작성 화면에서 `Developer Platform → Pages → Edit`는 선택 가능하지만 리소스 필터에 **전체 계정**만 있고 개별 Pages 프로젝트는 없다. 자격증명은 발급하지 않고 작성 화면에서 나왔다. 즉 같은 계정의 실험 프로젝트에 대해 CI 토큰의 쓰기 권한이 확장될 수 있다.

GitHub에는 이 브랜치를 `main`에 검토 가능한 형태로 반영하기 위해 [초안 PR #1](https://github.com/kjs83036/codygallery/pull/1)을 만들었다. 기존 P0 실험 브랜치 전체를 포함하므로 별도 검토와 필수 CI를 거친 뒤 병합 여부를 결정해야 한다.
PR 점검 시 변경 파일 **429개**, `reviewDecision=REVIEW_REQUIRED` 및 `mergeStateStatus=BLOCKED`가 관찰됐다. GitHub collaborator 조회에 `kjs83036` 한 계정만 보이고, `main`은 1건 이상의 승인 리뷰를 요구하며 관리자에게도 규칙이 적용된다. 신규 검토자 권한 부여나 보호 규칙 변경 없이 임의 병합할 수 없다.

실제 권한 분리 시에는 다음을 확인한다.

1. 기존 Pages 프로젝트들이 있는 Cloudflare 계정과 SP-10 또는 향후 운영 프로젝트의 배치·소유권을 확인한다. 계정 내 다른 프로젝트까지 쓰기 가능한 CI 토큰을 허용할 것인지 결정하며, 엄격한 경계가 필요하면 별도 Cloudflare 계정·역할 분리가 선행된다.
2. 계정 API Tokens에서 `Account → Cloudflare Pages → Edit`만 부여하고, Account resources를 **선택한 계정 한 개**로 제한한 배포 전용 토큰을 발급한다. 발급·회수 시 토큰 값을 로그, 대화, Git, 화면 기록에 남기지 않는다.
3. GitHub **Environment `sp10-pages-probe`의 Secret**으로만 `SP10_CLOUDFLARE_API_TOKEN`과 `SP10_CLOUDFLARE_ACCOUNT_ID`를 넣는다. Repository Secret이나 runner 로컬 파일로 중복 저장하지 않는다.
4. Cloudflare 계정의 사람/로컬 Pages Write 권한과 기존 Wrangler OAuth 세션, 다른 자동 배포 경로를 감사해 회수·권한 축소 가능성을 확인한다. 계정 소유자의 관리 권한은 그대로라면 provider 우회 가능성을 `FAIL`로 보존한다.
5. `main`에 워크플로가 병합되고 새 CI push run이 성공한 뒤, Actions에서 `SP10 승인형 Pages 합성 배포`를 `main` 기준으로 수동 실행한다. 성공한 push run ID를 전달하고 Environment 승인을 처리한다.
6. 실제 배포가 완료된 후 Cloudflare 원격 파일 SHA·구배포 URL·잘못된 자격증명 또는 무단 배포 시도 거부를 검증해야 provider 경계 부분 PASS로 평가할 수 있다.

## 현재 판정

- GitHub 계정 측 격리 Environment와 보호 브랜치·승인 규칙: **PASS** (실제 API 조회).
- GitHub CI run·아티팩트 검증 코드와 변경 범위 테스트: 로컬 **PASS**.
- Cloudflare Pages 전용 **쓰기 토큰** 발급·GitHub 환경 Secret 등록·토큰 실제 테스트: **BLOCKED_AUTH / NOT_RUN**. 비밀이 아닌 계정 ID만 환경 Secret으로 등록·조회 PASS.
- 로컬 및 사람의 기존 Pages Write 제거, 공급자 API를 통한 우회 재시험: **NOT_RUN**. 따라서 10-A 전체 **IN_PROGRESS / provider 강제 FAIL 유지**.

참고: [Cloudflare CI Direct Upload](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/), [Pages 권한](https://developers.cloudflare.com/workers/authorization/workers/#cloudflare-pages), [GitHub 배포 환경](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
