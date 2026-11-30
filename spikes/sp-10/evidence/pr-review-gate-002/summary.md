# SP-10 1인 개발용 GitHub PR 리뷰 게이트 조정 (2026-12-01 KST)

- 대상: `kjs83036/codygallery` 보호된 `main`, [PR #1](https://github.com/kjs83036/codygallery/pull/1).
- 변경 전 PR HEAD `debc493b5d5548bdca9794cb9e35a1c6d6b885d6`, base `3a09376f55d33b31ba26dc9d515b415db7c6188f`. 시작 작업 트리는 깨끗했다.
- 사용자 지시: **1인 개발에 불필요한 타인 승인 리뷰 필수 조건만 제거**, CI와 그 밖의 보호 규칙 유지.

## 실제 GitHub 적용 및 재조회

1. 사용자 계정의 `gh auth status --no-refresh --json hosts`에서 활성 로그인, `state=success`, `tokenSource=keyring` 확인.
2. GitHub `main` 보호 규칙 조회에서 승인 리뷰 **1건**, 필수 검사 `필수 합성 테스트`·`합성 후보 생성 (배포하지 않음)`, `strict=true`, `enforce_admins=true`, 강제 push와 브랜치 삭제 허용 `false` 확인.
3. `PATCH /repos/kjs83036/codygallery/branches/main/protection/required_pull_request_reviews`에 정수 `required_approving_review_count=0`만 전달했다. 첫 문자열 형식 요청은 HTTP 422로 거부되었고, 정수 형식 재요청은 HTTP 200으로 성공했다.
4. 재조회: `required_approving_review_count=0`, `dismiss_stale_reviews=false`, `require_code_owner_reviews=false`, `require_last_push_approval=false`. 필수 검사 두 개·strict·관리자 적용·강제 push/삭제 제한은 **변경 전과 동일**하며 `main.protected=true` 유지.
5. 동일 PR HEAD `debc493`의 [push CI #46458959415](https://github.com/kjs83036/codygallery/actions/runs/46458959415)와 [PR CI #46458976618](https://github.com/kjs83036/codygallery/actions/runs/46458976618)의 각 필수 검사 두 개 모두 PASS. PR API `isDraft=false`, `mergeStateStatus=CLEAN`, `mergeable=MERGEABLE`, `reviewDecision` 빈 값 확인.

## 판정

- **PASS:** 1인 개발 프로젝트에서 타인 승인 리뷰 의무만 제거하고 필수 CI 및 브랜치 보호 보존. PR #1의 해당 병합 차단 해소.
- **NOT_RUN:** `main` 병합 및 그 후 `main` push CI, GitHub Environment 수동 승인과 실제 Cloudflare Pages CI 배포·원격 바이트 확인. 이 보호 규칙 수정은 서비스 배포/공개 승인으로 확대하지 않는다.
- **남은 경계:** [provider 우회 FAIL](../provider-bypass-001/summary.md)과 SP-09 외부 백업·운영 안전 원장 검증 미완료는 유지. 다음 단계는 PR의 변경 범위 최종 확인 및 CI 조건 충족 상태에서 `main` 통합 여부 결정이다.
