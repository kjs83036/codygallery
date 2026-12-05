# 10-D 격리 브랜치 경로 로컬 설계 — 2026-12-06 KST

기준 `9630287`, G-002/T-003. 기존 main 전용 워크플로 및 보호 정책 무변경. 원격 변경 없음.

## 실행 가능한 부분과 비활성 부분

- [.github/workflows의 push preflight](../../../../.github/workflows/sp10-isolated-branch-preflight.yml)는 정확한 저장소/테스트 브랜치의 push만 허용한다. checkout SHA 일치, 읽기 전용 GITHUB_TOKEN, persist-credentials:false, 비밀 참조/Environment/배포 없음. `workflow_dispatch`의 기본 브랜치 등록 제약을 회피하기 위한 권한 우회가 아니라 무비밀 CI의 별도 push 이벤트 사용이다. 실제 GitHub 이벤트 실행은 NOT_RUN.
- [보호 작업 템플릿](../../isolated-route/protected-job.yml.template)은 워크플로 디렉터리 밖에 있고 조건이 항상 false이며 강제로 실패하는 단계만 포함한다. 승인 환경 `sp10-cron-isolated-test`를 분리할 설계일 뿐 Environment 생성 또는 배포가 아니다. 미생성 Environment를 job에서 참조하면 보호 없는 환경이 자동 생성될 수 있으므로 활성화 금지.
- [환경 계약](../../isolated-route/environment.json): 정확한 브랜치 하나의 custom policy, 필수 독립 reviewer, 자기 승인 및 관리자 우회 금지, 기존 격리 자격증명만 Environment 범위에서 사용, 원격 실행 비활성. 실제 설정이나 사용자 ID는 확인되지 않았다. 테스트 브랜치의 수정 권한 자체가 Secret 접근 권한이 되지 않도록 워크플로 변경 통제 및 검토된 SHA 결속이 필요하다.
- [로컬 검사기](../../verify_isolated_route.py): push/checkout SHA, 환경 정책, 합성 외부 증거 계약 확인. 독립 신원/승인·격리 자격증명과 쓰기/정리 범위·테스트 Discord·고유 Worker/Pages·Free 및 잔여량이 부족하면 거부. 전부 충족한 합성 자료도 실제 검증기 미설정으로 BLOCKED. 파일/환경 변수의 주장만으로 승인하지 않는다. 격리 자원 이름은 제안값이며 기존 자원 존재/소유 확인 아님. Free 예산은 실험의 최소 모의 기준(48회/일, DO 읽기/쓰기 및 저장 여유)이며 공급자 실제 한도·총 사용량·실행 및 정리 비용을 대신하지 않는다. 기존 Worker 구성 검사는 기존 후보의 정적 검증에 한하며 신규 이름의 배포 파일은 준비하지 않았다.

## 검증 증거

- Python 관련 회귀 77 PASS (격리 경로, 기존 Free/브랜치 정책, 결정 정합성). 잘못된 push/HEAD, 정책 완화, 기존 자원 이름, 누락된 권한/자격증명/무료 한도, bool 위장 수치 및 완전한 모의 증거에서도 실행 불가 확인.
- 실제 로컬 HEAD를 이용한 push 환경 모의 CLI: PASS_LOCAL_PREFLIGHT_CONTRACT; BLOCKED_EXTERNAL_VERIFIER_UNCONFIGURED. 기존 Free 설정 PASS, Node 24/24 PASS. 기존 설치 PyYAML BaseLoader로 YAML push/job 구조 PASS. GitHub 원격 실행/승인/배포는 NOT_RUN.

## 최소 외부 선행조건

1. 실제 저장소의 Environment 기능/요금제/승인 규칙 지원 확인, 격리 환경을 사전에 보호 상태로 구성(정확한 브랜치, 독립 reviewer 및 우회 금지). 기존 main 환경/워크플로는 보존. 승인 대기 중 HEAD 변경 거부 및 승인된 immutable SHA의 workflow 검토, 신뢰된 공급자 API 검증 필요. 테스트 브랜치 push 자체는 보호된 배포 권한이 아니다.
2. 기존 승인된 자격증명이 실제 격리 전용 환경에서 사용 가능한지 확인. 기존 main Environment Secret은 자동 상속되지 않으며 복제/새 토큰/권한 확대 금지. 계정 범위 토큰이 운영도 수정할 수 있으면 격리 요구 충족으로 보지 않는다. 실제 호출자 신원 검증 수단과 reviewer 결속 구현 필요.
3. 고유 Worker/Pages/DO와 테스트 전용 Discord, 외부 장애 없는 테스트 대역·상태 전환, 실제 Free 계정 잔량/비용/CPU 및 정리 권한·대상 확인. 신규 격리 전용 Worker/Pages 구성과 정리 계획은 이 근거에 결속한 후 별도 검증. 현재 배포 가능 경로 없음, 실제 Cron/DO/ACK/pending NOT_RUN.

D-002/009/011 유지, D-012 PROPOSED, SP-10 IN_PROGRESS. 다른 SP 착수 없음.
