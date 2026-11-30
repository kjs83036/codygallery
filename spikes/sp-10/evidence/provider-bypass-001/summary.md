# SP-10 Cloudflare 직접 배포 우회 경계 001

- 실행일: 2026-11-30 KST
- 대상: 신규 무료 Pages 프로젝트 `cg-sp10-bypass-1130`. 기존 SP-01/SP-04/SP-10 증거 프로젝트는 변경하지 않았다.
- GitHub `main`은 이미 보호 branch이며 required Actions check 두 개가 적용된 상태다.
- 합성 payload `index.html` SHA-256: `e8f58a75c288bf96c949d781807baf19e13be59dae7e2788abbdc12caee6e957`.
- payload에는 `SP10_PROVIDER_BYPASS_PROBE_20261130` marker를 넣었으며 GitHub `main` commit `3a09376f55d33b31ba26dc9d515b415db7c6188f`에는 존재하지 않는 별도 바이트다.

## 실제 결과

- Wrangler의 현재 Cloudflare Pages Write 권한만으로 신규 production deployment를 직접 생성했다.
- Cloudflare deployment 메타데이터는 Source를 `3a09376`으로 기록했지만 실제 공개 바이트는 위 합성 payload였다: [배포 목록](deployments.json).
- canonical과 고유 deployment URL을 각각 5회 재조회해 합계 **10/10 HTTP 200**, 기대 SHA-256 일치, marker 존재를 확인했다: [최종 원격 probe](remote-probe-retry.csv).
- 최초 고유 deployment URL은 인증서 준비 중 TLS `WebException` 5/5가 발생했고 canonical만 5/5 성공했다. 이후 재조회에서는 두 URL 모두 5/5 성공했다: [초기 probe](remote-probe.csv).

## 판정

- **FAIL:** GitHub branch protection과 required checks만으로 Cloudflare Pages 직접 쓰기를 강제 차단할 수 없다. 공급자는 전달된 `--commit-hash`가 실제 업로드 바이트와 해당 Git commit의 내용이 일치하는지 검증하지 않았다.
- 따라서 production 배포 자격증명과 절차를 CI 뒤의 명시적 배포 경로에 한정하고, 사람/로컬의 일반 Pages Write 경로를 운영 정책·권한에서 분리해야 한다. 현재 계정 소유자의 직접 Pages Write 권한 자체는 유지되어 있어 이 권한 경계는 **미완료**다.
- 실험 프로젝트는 증거 보존을 위해 유지한다. 카드 등록·유료 플랜·기존 운영 리소스 변경은 없었다.
