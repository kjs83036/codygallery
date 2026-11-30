# SP-10 PR #1 리뷰 게이트 실제 상태 (2026-12-01 KST)

- 대상: [PR #1](https://github.com/kjs83036/codygallery/pull/1), `feat/sp-01-cloud-spike` → 보호된 `main`.
- 조사 기준 HEAD: `87b37c4069339c7c9fad013764d7066c6a94420b`, base `3a09376f55d33b31ba26dc9d515b415db7c6188f`. PR은 81커밋·445개 파일을 포함한다.

## 확인한 사실

1. `gh pr view 1`과 GitHub PR API: 원래 Draft였으나 검증 결과/현재 토큰 발급 상태를 설명에 반영한 뒤 **Ready for review**로 변경했다. 재조회 결과 `isDraft=false`, `mergeStateStatus=BLOCKED`, `reviewDecision=REVIEW_REQUIRED`, 제출된 리뷰 0건, 요청된 검토자 0명이다.
2. `main` branch protection API: 승인 리뷰 **1건 필수**, `enforce_admins=true`, `strict=true`, 필수 status check는 **필수 합성 테스트**, **합성 후보 생성 (배포하지 않음)** 두 개다. GitHub collaborators API에는 현재 저장소 소유자 `kjs83036` 한 계정만 표시된다.
3. 같은 HEAD의 [push run #46457172491](https://github.com/kjs83036/codygallery/actions/runs/46457172491)과 [PR run #46457191997](https://github.com/kjs83036/codygallery/actions/runs/46457191997)은 두 필수 job 모두 `completed/success`; PR checks에서도 네 성공 상태를 확인했다.
4. 처음 확인한 HEAD의 로컬 `codygallery-sp01` 가상환경에서 `python -m pytest spikes/sp-10/tests/test_verify_pages_ci.py -q` **12 PASS**, `python -m pytest spikes/sp-10/tests -q` **66 PASS**. 일반 시스템 Python에는 pytest가 없어 직접 실행 실패했지만 기존 가상환경으로 정상 검증했다. `git diff --check` PASS.
5. 실제 CI 배포 작업의 `cloudflare/wrangler-action@v4` 태그는 GitHub 원격 ref 조회로 존재 확인. 이는 실제 워크플로 실행·배포 성공을 뜻하지 않는다.
6. 후속 읽기 전용 코드 검토에서 GitHub Environment 승인 대기 중 `main`이 전진하면 옛 후보를 배포할 수 있음을 확인했다. 배포 작업의 승인 **이후**, Cloudflare 쓰기 바로 전에 GitHub API의 최신 `refs/heads/main` SHA와 워크플로 커밋을 대조하고 다르면 중단하도록 보강했다. 회귀는 관련 **13 PASS**, SP-10 전체 **67 PASS**. 배포 호출까지의 극히 짧은 경합과 GitHub 외 공급자 쓰기 경로는 여전히 남는다.
7. 같은 검토에서 **운영 안전 원장의 최신 sequence·차단 URL·실제 DB schema 검증 부재**, **Cloudflare production/preview 구분과 원격 canonical 파일 검증 부재**를 확인했다. 고정 `example.invalid` 합성 후보만 배포하는 현재 범위에서는 실제 학생 URL 재노출을 실증한 것은 아니다. 이 둘은 실제 운영 배포 게이트로 확대하기 전 해결할 조건이며, 첫 CI 실배포가 성공하더라도 공급자 상태의 추가 원격 증거가 필요하다.

## 판정과 후속 게이트

- **PASS:** PR 설명의 잘못된 토큰 0개/오래된 검증 수치 정정, Draft 해제, 검증 가능한 HEAD의 필수 CI 및 후속 main 전진 방지 로컬 회귀.
- **BLOCKED_REVIEW:** 승인 리뷰 1건을 실제로 충족할 독립 검토자가 아직 없다. 소유자가 작성한 PR의 자기 승인이나 AI 코드 리뷰는 GitHub의 승인 조건을 충족한 것으로 취급하지 않는다. 새 협업자 초대/권한 변경은 사용자 확인 전 실행하지 않는다.
- **NOT_RUN:** `main` 병합, 병합 후 새 push CI, GitHub Environment 승인 및 Cloudflare Pages 실제 CI 업로드·원격 파일 바이트 검증. 기존 Cloudflare 프로젝트는 변경하지 않았다.
- **다음 행동:** 사용자가 신뢰할 수 있는 독립 GitHub 검토자 계정을 정해 협업자 초대를 승인하고, 초대 수락 뒤 PR 승인 리뷰를 요청한다. 또는 리뷰 규칙 변경을 사용자가 명시적으로 결정해야 한다. 보호 규칙을 임의 완화·우회하지 않는다.
