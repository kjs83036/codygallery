# SP-10 Cloudflare Pages 계정 API 토큰 및 GitHub Environment Secret 001

- 일시: 2026-12-01 KST
- 대상: 기존 Cloudflare 계정, GitHub `kjs83036/codygallery`의 `sp10-pages-probe` Environment. **새 Cloudflare 계정·프로젝트를 생성하지 않았다.**
- 토큰 표시명: `codygallery-sp10-github-actions-pages`; 권한 정책: 기존 계정에 대한 `Pages Write` 한 개; 만료: **2027-03-01(90일)**. 개별 Pages 프로젝트 단위의 권한 제한은 제공되지 않았다.

## 직접 확인한 결과

1. Edge의 실제 Cloudflare 계정 API 토큰 발급 양식에서 `Developer Platform → Pages → Edit`만 선택하고, 최종 검토에서 이름·권한·만료일을 확인한 후 생성했다. 생성 뒤 Cloudflare 토큰 목록에서 새 토큰 표시명을 확인했다.
2. 생성 화면의 일회 표시 토큰을 클립보드로 복사한 뒤, 원문을 로그·채팅·저장소·명령행 인수에 출력하지 않고 `gh secret set SP10_CLOUDFLARE_API_TOKEN --env sp10-pages-probe --repo kjs83036/codygallery`의 표준 입력으로 전달했다. 이후 클립보드를 비웠다.
3. GitHub REST로 Environment Secret `SP10_CLOUDFLARE_ACCOUNT_ID` 및 `SP10_CLOUDFLARE_API_TOKEN` **2개**의 이름·등록 시각을 재확인했다. Repository Actions Secret 수는 **0개**여서 토큰이 저장소 전체에 노출되지 않는다.
4. 발급 토큰을 임시 프로세스 환경 변수로만 설정한 로컬 `wrangler pages project list`의 종료 코드 **0(PASS)**으로 Pages 목록 조회 권한을 확인했다. 기존 프로젝트 배포·수정·삭제는 실행하지 않았다.
5. Cloudflare의 일회 토큰 표시 화면을 종료하고 일반 토큰 목록으로 돌아왔으며, 임시 프로세스 환경 변수와 클립보드는 정리했다.

## 남은 검증 및 보안 경계

- **PASS:** 토큰 발급·Pages 조회 사용 가능·GitHub Environment Secret 등록 및 범위.
- **NOT_RUN:** GitHub Environment 승인 뒤 `main`에서 실행하는 실제 Pages 업로드, 실제 원격 배포 파일 바이트/소스 SHA 확인, 승인 전 비밀 접근 차단의 원격 시험. 배포 워크플로는 현재 feature 브랜치에만 있고 [Draft PR #1](https://github.com/kjs83036/codygallery/pull/1)은 리뷰 요구로 병합 BLOCKED.
- **FAIL 유지:** 기존 계정 소유자 및 로컬 Wrangler OAuth의 Pages Write 경로가 GitHub CI를 우회할 수 있다는 [provider-bypass-001](../provider-bypass-001/summary.md) 결과는 토큰을 발급했다고 사라지지 않는다. 사용자 방침은 동일 계정 재사용, 실험 프로젝트 정리는 나중이며, 계정 소유자의 예외적 직접 배포 가능성은 개인 운영 위험으로 분리 관리한다.
- 비밀 토큰의 실제 문자 값·계정 식별자·인증 세부정보는 증거 파일에 남기지 않았다. 만료 전 회전이 필요하다.
