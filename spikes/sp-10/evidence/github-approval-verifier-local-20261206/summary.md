# 10-D GitHub 승인 증거 검증기 로컬 검증

기준 `de1ae4e6baaf19023baa1216e5689bf9fb13a947`, 지정 테스트 브랜치. 이번 실행에서는 원격 재조회/승인/변경 없음.

- `verify_github_approval.py`는 GitHub REST GET 전용 전송 계층과 검증 함수를 제공한다. 저장소 및 head 저장소, 정확한 workflow path, push 이벤트, run ID와 attempt endpoint, 승인 SHA와 현재 브랜치 HEAD, Environment 이름/ID, 지정 사용자 login/ID, 1인 승인 정책과 관리자 우회 금지, 정확한 브랜치 정책을 대조한다. 승인자와 실행자가 동일해도 허용한다.
- 공식 run 단위 `/approvals`에는 attempt 결속 필드가 보장되지 않는다. 최초 시도만 존재하는 run에 한해서 run ID로 이력을 결속하고, 이후 재실행은 별도 증거 없이 차단한다. 조회 시작/끝의 run attempt 및 HEAD를 재확인한다. 비어 있거나 복수/혼합 이력, 거절, 다른 환경/승인자, 명시된 attempt 불일치, API 실패·분할 응답은 차단한다. 조회는 원자적 스냅샷이 아니며 실제 사용 직전 재검증이 필요하다.
- GET 전송은 고정 GitHub API 호스트/저장소, 기존 토큰 메모리 사용, 리다이렉트 금지 및 Link 응답 거부를 적용한다. 실제 승인 발행 또는 배포 경로와 연결하지 않는다. 성공 결과도 승인 증거만 의미하며 실제 운영자 인증·배포 허가가 아니다.

## 검증

- `python -m pytest spikes/sp-10/tests/test_verify_github_approval.py spikes/sp-10/tests/test_isolated_route.py spikes/sp-10/tests/test_free_cron_deploy_policy.py spikes/sp-10/tests/test_decision_consistency.py -q`: 126 PASS. 네트워크 없는 대역 테스트.
- 이전 세션 실제 GET: CI [#47542807566](https://github.com/kjs83036/codygallery/actions/runs/47542807566) success, SHA `de1ae4e6baaf19023baa1216e5689bf9fb13a947`, attempt 1, approvals `[]`. **실제 승인 증거 없음/BLOCKED**, 이번 검증기 실제 API 호출 NOT_RUN. 환경 ID 29690720327, 지정 승인자 ID 26050767, 자기 승인 허용, 관리자 우회 금지, 정확한 브랜치 1개 및 Secrets 0은 이전 조회 증거.
- 기존 합성 Worker `cg-sp10-synthetic-cron-probe` 최신 버전 `0e29303a`, Discord Secret 이름만 존재, 관리자 Secret 없음은 이전 읽기 조회 결과. 운영 완전 분리 및 최소 권한, 현재 Free 잔량/테스트 채널/정리 범위 미확인으로 재사용 BLOCKED. 기존 광범위 OAuth는 격리 자격증명으로 불인정. 실제 호출자 검증기 결선과 격리 자격증명 확인 전 배포 금지.
- 10-C는 SP-09 독립 신뢰 하한/키/복구, 실제 DB 신원과 제품 스키마/CDN 검증 별도 의존. SP-10 IN_PROGRESS.
