# SP-10 보호된 main 통합 및 승인형 배포 사전 검증 (2026-12-01 KST)

## 실제 GitHub 결과

- [PR #1](https://github.com/kjs83036/codygallery/pull/1)은 `8d9d4bcb1e976f931319665e4093b56e9e108c0b`에서 필수 검사 4개 성공과 `mergeStateStatus=CLEAN` 확인 후 **MERGED**. 병합 커밋 `cd589c2b1b8c657c4796ea635d042c6e05a30714`.
- 원격 `main` SHA는 위 병합 커밋과 일치하고 `protected=true`를 재조회했다. 승인 리뷰 요구 0, 필수 검사 `필수 합성 테스트`·`합성 후보 생성 (배포하지 않음)`, `strict=true`, 관리자 보호 적용 상태는 유지했다.
- [병합 후 push CI #46461847934](https://github.com/kjs83036/codygallery/actions/runs/46461847934): `main`의 해당 SHA, 전체 실행 `completed/success`, 필수 두 작업 모두 `completed/success` **PASS**.
- 동일 CI run ID를 인수로 [승인형 Pages 워크플로 #46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236)를 `main`에서 수동 시작했다. 정확한 GitHub CI·합성 아티팩트 바이트를 확인하는 `preflight` **success**, `sp10-pages-probe` 보호 Environment의 공급자 배포 작업은 **waiting**.
- 보호 Environment는 `protected_branches=true`, 계정 소유자 필수 승인 규칙이다. 배포 작업은 아직 실행되지 않았으며 Cloudflare 새 배포·원격 바이트 검사는 **BLOCKED_USER_APPROVAL / NOT_RUN**이다.

## 로컬 검증

- 기존 `codygallery-sp01` Python 가상환경으로 `spikes/sp-03/tests`, `spikes/sp-04/tests`, `spikes/sp-09/tests`, `spikes/sp-10/tests` **248 PASS / 1 SKIP**, `spikes/sp-01/tests` **9 PASS**.
- `spikes/sp-10` Python `compileall` PASS. 기본 시스템 Python의 pytest 부재는 기존 가상환경을 사용해 해소했다.

## 판정과 후속

- **PASS:** 보호된 `main`으로 병합, 동일 SHA의 실제 push CI 및 배포 후보의 별도 사전 검증.
- **BLOCKED_USER_APPROVAL:** 배포 run #46462087236의 `승인 후 전용 Pages 프로젝트에만 배포` 환경 승인은 사용자가 GitHub에서 처리. 승인 완료 뒤 전용 `codygallery-sp10-20261130a`의 canonical·고유 배포 URL 및 바이트를 새로 검증한다.
- **미해결 FAIL:** [provider-bypass-001](../provider-bypass-001/summary.md)의 관리자/로컬 Wrangler Pages Write 직접 배포 우회는 그대로 존재한다. 외부 오프호스트 신뢰 원장·실제 Discord 알림 및 제품 배포 인수 기준도 미충족이다. 기존 실험/운영 자원 삭제·서비스 공개를 하지 않았다.
