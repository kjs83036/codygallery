# SP-10 GitHub 승인형 Pages CI 권한 경계 001

- 수행일: 2026-12-01 KST
- 대상: GitHub `kjs83036/codygallery` 및 SP-10 전용 Pages 실험 프로젝트 `codygallery-sp10-20261130a`.
- 사전 상태: GitHub Environment 0개, Actions Repository Secret 0개. `main`은 2개 required GitHub Actions check와 PR 승인 1건, 관리자 포함 보호 규칙 적용.

## 실제 변경 및 검증

1. GitHub REST `PUT /repos/kjs83036/codygallery/environments/sp10-pages-probe`로 Environment 생성.
2. 동일 Environment에 `deployment_branch_policy.protected_branches=true`, `custom_branch_policies=false`, `required_reviewers`로 `kjs83036`를 설정하고 GET으로 재조회. 둘 다 실제 설정값 일치 확인.
3. `GET /repos/kjs83036/codygallery/environments/sp10-pages-probe/secrets`는 `total_count=0`; 토큰/계정 비밀을 저장하거나 출력하지 않음.
4. [수동 배포 워크플로](../../../../.github/workflows/sp10-pages-gated-deploy.yml)와 [CI 검증 코드](../../verify_pages_ci.py) 추가. `main` 정확 SHA, 성공한 `push` CI run, 필수 2 job, run attempt, 명시적 ZIP 이름, 후보 바이트와 고정 합성 catalog/HTML/manifest의 일치 확인 후 승인 환경 사용.
5. 기존 SP-10 기존 검증과 신규 [보안 회귀](../../tests/test_verify_pages_ci.py) 로컬 테스트 실행. 테스트의 성공은 실제 배포나 Cloudflare 계정 권한 변경을 뜻하지 않음.
6. `f3ffb37f90a354c39f50dbc2592df45de1aaee9e` 푸시 후 [GitHub Actions run #46446763637](https://github.com/kjs83036/codygallery/actions/runs/46446763637)에서 두 CI job `completed/success`, Ubuntu **245 PASS / 2 SKIP** 확인.
7. 같은 run의 `sp10-synthetic-candidate-46446763637-1`(artifact ID `15392416445`, ZIP SHA-256 `ecf785b5ebfaa96868b5f51168fcdbb284b8e9bb497b63896cb2b96e56657ca6`)을 GitHub에서 직접 내려받고 `verify_pages_ci.py candidate --dir <임시 폴더> --sha f3ffb37f90a354c39f50dbc2592df45de1aaee9e` 실행 **PASS**. 임시 파일은 검증 뒤 정리.
8. GitHub Environment에 비밀이 아닌 `SP10_CLOUDFLARE_ACCOUNT_ID`만 Secret으로 등록, GET에서 이름과 개수 `total_count=1` 확인. 토큰 Secret 없음.
9. Edge의 실제 Cloudflare 계정 API 토큰 관리에서 첫 토큰 생성 안내, 사용자 토큰 화면에서도 0개를 확인. 로컬 Wrangler `whoami`는 암호화된 OAuth 로그인과 `pages (write)`를 보고했으며, `wrangler pages project list`에는 동일 계정의 코디갤러리 실험 프로젝트 4개만 존재했다. 계정 토큰 작성 화면의 `Pages → Edit` 정책에서 scope가 전체 계정이며 개별 Pages 프로젝트 선택지가 없음을 확인했다. 토큰 **미발급**.
10. [Draft PR #1](https://github.com/kjs83036/codygallery/pull/1)을 `feat/sp-01-cloud-spike` → `main`으로 생성. 브랜치 차이는 429개 파일로서 SP-10만의 좁은 PR이 아니며, 병합하지 않았다.
11. PR 조회 결과 `reviewDecision=REVIEW_REQUIRED`, `mergeStateStatus=BLOCKED`. Repository collaborators는 계정 소유자 `kjs83036` 1명만 반환, `main`은 승인 1건 요구·관리자에게도 적용. 임의 병합/협업자 초대/보호 규칙 약화 없음.

## 판정

- **PASS:** GitHub 계정의 Environment 생성·승인/브랜치 제한 GET 재확인.
- **PASS (로컬):** 검증 로직, 잘못된 CI run·branch·SHA·작업 결과·manifest·파일 변조 차단.
- **PASS (원격):** 새 코드가 포함된 feature 브랜치의 합성 CI run 두 job 및 내려받은 합성 후보 바이트 검증.
- **PASS (실계정 조회/준비):** Wrangler 쓰기 권한과 Pages 프로젝트 범위 확인, 토큰 부재·계정 범위 제약 확인, 비밀이 아닌 환경 계정 ID 등록/조회, Draft PR 생성.
- **NOT_RUN:** 새 수동 승인형 배포 워크플로의 `main` 실행, Cloudflare CI deployment, provider 원격 byte probe.
- **BLOCKED_AUTH:** Cloudflare 전용 Pages Write 토큰과 환경 Secret 구성, 소유자/로컬 Pages Write 권한 축소. 공식 API에서는 Pages Write가 계정 단위라 다른 프로젝트의 권한까지 분리되는지 추가 검증과 계정 소유권 결정 필요.
- **FAIL 유지:** [기존 직접 배포 우회](../provider-bypass-001/summary.md). D-009 PROPOSED, SP-10 IN_PROGRESS.

[권한 분리 설계와 필요 조건](../../CI_PAGES_ACCESS.md).
