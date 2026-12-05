# 10-D 격리 Environment 1인 승인 정책 — 2026-12-06 KST

기준 `035420a`, 사용자 승인으로 **sp10-cron-isolated-test에 한해 Prevent self-review OFF**. 이전 [격리 경로 설계](../isolated-route-local-20261206/summary.md)의 독립 승인자/자기 승인 금지 조건만 SUPERSEDED. 필수 수동 승인과 관리자 우회 금지, 정확한 테스트 브랜치, 실제 호출자 신원 확인, SHA/승인 기록 결속, D-002/009/011 및 기존 main 보호 유지. 1인 승인은 독립 검토가 아님을 수용한 제한적 예외이며 운영 권한 확대가 아니다.

## 실제 읽기 전용 증거

- 기존 원격 무비밀 push CI [#47540136175](https://github.com/kjs83036/codygallery/actions/runs/47540136175) success, SHA `035420ac6339e52129e97a2b81ebcd8b1d71e2f8` (직전 세션 확인).
- GitHub REST GET: 환경 `sp10-cron-isolated-test`, required reviewer `kjs83036` 1명, prevent_self_review=false, can_admins_bypass=false, custom_branch_policies=true, protected_branches=false. branch-policies GET 1개 `fix/sp10-private-monitor-admin-20261205` (type branch). Secrets GET은 기존 활성 계정 403, 기존 등록 관리자 계정으로 전환 후 total_count=0 성공. 양 계정 keyring 인증 확인, try/finally로 기존 활성 `kjs8303` 복원 확인. 환경 변경 없음.
- 기존 Wrangler 4.170.0 `whoami` 성공. 기존 OAuth에는 Workers Scripts/Pages 및 기타 계정 범위 쓰기 권한이 있으므로 격리 전용 자격증명으로 인정하지 않는다. 비밀값 조회/출력/복제 없음. 실제 현재 Free 잔량, 신규 격리 자원 소유/정리 범위, 테스트 Discord 채널 신원은 미확인(현재 연결 브라우저에 관리 콘솔 없음). 12월 2일 Free 계정 및 12월 1일 Discord ACK 증거는 현재 격리 대상의 증명이 아니다.

## 로컬 계약 및 검증

- 환경 계약에 정확한 승인자와 자기 승인 허용을 반영. 합성 외부 증거에서 승인자/환경/승인 run ID/승인 SHA/현재 SHA를 기대 SHA와 결속하고 관리자 우회/신원 미검증/권한 누락 등 기존 거부 유지. 실제 공급자 증거 검증기가 없어 완전한 합성 증거도 BLOCKED. GitHub 승인자와 관리 호출자 인증은 별개다.
- Python 관련 회귀 89 PASS. 기존 main 워크플로 및 무비밀 push 워크플로, 비활성 보호 job 무변경. 실제 실행 NOT_RUN.

## 최소 후속

기존 격리 전용 자격증명 존재와 사용 허용 범위(현재 Environment Secrets 0), 실제 신원 검증기 및 공급자 승인 기록 검증 계약, 현재 Free/잔량·정리 범위·테스트 Discord 채널을 확인해야 한다. 광범위 OAuth 사용, 신규 Secret/권한, 운영 접근 및 실제 배포 금지. SP-10 IN_PROGRESS, D-012 PROPOSED.
