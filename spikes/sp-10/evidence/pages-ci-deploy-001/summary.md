# SP-10 GitHub Environment 승인 후 Cloudflare Pages 실제 배포 (2026-12-01 KST)

## 승인 및 공급자 배포 증거

- 범위: 기존 전용 합성 프로젝트 `codygallery-sp10-20261130a`의 production. 운영 웹서비스, AWS/Neon/Discord, 다른 Pages 프로젝트는 배포 대상이 아니다.
- 배포 대상 원본: 보호된 `main` 커밋 **`e3ea6a79500e2df368eee774037bae450921ff73`**. [GitHub push CI #46464784447](https://github.com/kjs83036/codygallery/actions/runs/46464784447)의 필수 검사 두 작업 모두 `completed/success`. 해당 CI에서 내려받은 `sp10-synthetic-candidate-46464784447-1`의 [`candidate.json`](candidate/candidate.json)·`index.html`·`catalog.json`은 `verify_pages_ci.py candidate`에서 SHA·manifest·소스 바이트 **PASS**.
- [승인형 Pages Actions 실행 #46464992801](https://github.com/kjs83036/codygallery/actions/runs/46464992801): `headBranch=main`, `headSha=e3ea6a7…`, `workflow_dispatch`, 전체 `completed/success`. `GitHub CI와 합성 바이트 검증` 작업은 success(2026-11-30 16:42:48 UTC), 보호 Environment `sp10-pages-probe` 승인 후 `승인 후 전용 Pages 프로젝트에만 배포` 작업도 success(2026-12-01 **00:41:57 UTC / 09:41:57 KST**).
- 배포 작업 로그에서 검증된 두 asset이 기존 계정 저장소에 재사용되어 `Uploaded 0 files (2 already uploaded)`로 표시됐고, `Deployment complete!` 및 신규 고유 배포 주소 `https://23f0d23b.codygallery-sp10-20261130a.pages.dev`를 확인했다. 이 재사용은 검증 실패가 아니며, **새 production deployment 실행**은 성공으로 기록됐다.
- 원격 `main` 조회에서도 대상 SHA와 동일한 커밋을 확인했고 `protected=true`, Environment `protected_branches=true`와 `required_reviewers` 규칙이 유지됐다. 이전 SHA의 승인 대기 [#46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236)은 `cancelled`이고 이번 배포에 사용하지 않았다.

## 직접 원격 바이트 확인

- [`remote-current/summary.json`](remote-current/summary.json) 및 [`responses.csv`](remote-current/responses.csv): canonical `https://codygallery-sp10-20261130a.pages.dev`와 신규 deployment `23f0d23b`에서 각 `index.html`·`catalog.json` **5회씩, 20/20 HTTP 200·기대 바이트 일치 PASS**. CI 후보와 비교하여 HTTP 본문·SHA-256 모두 동일했다.
- [`remote-history/summary.json`](remote-history/summary.json) 및 [`responses.csv`](remote-history/responses.csv): 과거 합성 배포 `1c5eac80`, `8c70d695`의 고유 주소에서도 두 파일을 각 3회씩 조회해 **18/18 HTTP 200·기대 바이트 일치 PASS**. 두 과거 URL이 여전히 공개 접근 가능하므로 SP-04의 안전 제거 게이트는 **미충족**.
- 기대 파일 SHA-256: `index.html` = `1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd`; `catalog.json` = `bd8276715b7629aa33d8057d7090b578d8f76effd20742070dab3773815dd404`.
- 원시 CSV에는 URL별 HTTP 상태·실제 본문 SHA-256·기대 SHA-256·동일 여부·오류가 기록되어 있다. 과거 SP-04/10의 초기 고유 주소 TLS 실패 기록이나 provider 직접 쓰기 우회 FAIL은 이번 성공으로 소급 변경하지 않는다.

## 판정과 잔여 경계

- **PASS:** 계정 소유자 승인 → 보호 `main`의 성공한 CI run/합성 artifact 확인 → 지정된 격리 Pages 프로젝트 실제 배포 → canonical·신규 deployment의 반복 원격 바이트 대조. GitHub Environment 승인 대기 차단은 **해소**.
- **FAIL 유지:** [provider-bypass-001](../provider-bypass-001/summary.md). 관리자/로컬 Wrangler의 계정 수준 `Pages Write`는 여전히 GitHub CI 없이 공급자에 직접 쓸 수 있다. 이번 성공은 **정상 승인형 경로**의 증거이며 공급자 우회 불가능성의 증명이 아니다.
- **NOT_RUN/BLOCKED:** 정식 제품의 최신 안전 원장·차단 작품/URL·schema와 연동한 릴리스, 과거 고유 URL 제거·타 PoP/원격 경합, 실제 잘못된 쓰기 자격증명으로 공급자 변경 거부, 운영 DB/AWS 제품 배포·롤백, Discord 실전 알림과 실제 공개 E2E. 이 증거만으로 P1 공개를 허가하지 않는다.
