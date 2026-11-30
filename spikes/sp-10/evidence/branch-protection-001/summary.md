# SP-10 GitHub main 보호 규칙 적용 001

- 확인일: 2026-11-30 KST
- 저장소: `kjs83036/codygallery`
- 대상 branch: `main`
- GitHub UI가 `Branch protection rule created.`를 표시했고 `main` 규칙이 1개 branch에 적용됨을 확인했다.
- 일반 branch API에서 `protected=true`, `protection.enabled=true`를 확인했다.
- required status checks는 GitHub Actions의 `필수 합성 테스트`, `합성 후보 생성 (배포하지 않음)` 두 개이며 `enforcement_level=everyone`으로 확인됐다.
- 규칙 편집 UI에서도 두 check가 required 목록에 남아 있어 각각 `Remove ... as a required status check` 컨트롤이 표시됨을 확인했다.
- 생성 시 설정한 PR 필수, branch 최신 상태 요구, bypass 금지 항목은 같은 규칙 편집 화면에 유지됐다. GitHub App의 상세 protection REST endpoint는 관리 권한 부족으로 403이므로 세부 JSON 전체를 별도 API 증거로 수집하지 못했다.

## 판정

- **PASS:** `main`은 보호 branch이며 SP-10의 두 GitHub Actions check가 required status check로 실제 적용됐다.
- 이 검증은 merge 전에 CI 성공을 요구하는 GitHub branch protection을 증명한다. Cloudflare Pages Write 권한을 가진 관리자가 GitHub 밖에서 직접 배포/rollback하는 경로까지 차단하는 것은 별도 provider 권한 게이트다.
