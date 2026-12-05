# 10-D 신원 결속 및 보호 배포 사전 검사 — 2026-12-05

기준 `4ac22b1`. 원격 변경 없음. 기존 공유 Secret 인증 뒤에 신뢰된 실행 환경에서 주입하는 검증 함수 인터페이스를 추가했다. 실제 인증 수단은 미정이므로 배포용 Worker는 검증기를 연결하지 않으며 읽기와 검토 모두 기본 차단한다. 검증 결과의 authorized 및 subject를 확인하고 reviewer는 subject에서만 결정한다. 요청에 reviewer가 포함되면 거부한다. 증거 입력 자체를 신원으로 신뢰하지 않는다. 로컬 대역의 검증 함수는 합성 fixture 전용이며 실제 인증 구현이 아니다.

## 검증

- Node 24/24 PASS: 잘못된 Secret, 신원 미설정, 임의 신원 객체/위조 reviewer, 검증 거부/예외, 형식 오류를 DO 접근 전에 차단; 승인된 신원에서 reviewer 결속.
- workerd/SQLite 통합 1/1 PASS: 배포용 원본의 올바른 Secret도 기본 거부, 테스트 전용 검증기 주입 후 실제 RPC·재기동·pending·중복·ACK 대역 검증. 실제 원격 인증이나 Discord 전달 증거가 아니다.
- Python 41/41 PASS: 기존 CI 출처/HEAD, Workers Scripts GET 대역, 무료 설정, 보호 환경/개발 PC 정책. 테스트 브랜치의 성공한 CI도 현재 게이트에서 거부. 워크플로/권한 변경 없음.

## 읽기 전용 preflight 근거와 한계

- `verify_pages_ci.py`: GitHub GET 기반 run/repository/HEAD/필수 job·attempt·현재 main 일치 검증. 테스트 브랜치는 허용하지 않는다. 실제 Environment 허용 브랜치·reviewer 권한의 현재 상태 자체는 증명하지 않는다.
- `verify_worker_token.py`: Workers Scripts GET 성공 여부만 확인. 쓰기·삭제 범위나 Free 잔량·대상 격리·정리 가능성을 증명하지 않는다. 기존 [원격 배포](../cron-free-remote-deploy-20261202/summary.md)와 [계정 조회](../cloudflare-free-account-20261202/summary.md)는 12월 2일 증거이며 현재 상태로 간주하지 않는다.
- `verify_free_cron_config.py`: 고정 합성 Worker 이름·Cron·SQLite DO·비공개 구성 확인. 실제 공급자 계정 한도/과금 여부는 별도 읽기 확인 필요. 직전 로컬 gh 인증 점검 출력 없음으로 정상 인증 미확인; 재인증/비밀 조회 없음.

## 남은 필수 조건

- 승인된 격리 호출자와 신원 검증 방식(발급자/대상/유효기간/권한 등 해당 방식의 검증 계약) 확정 후 신뢰된 검증기 결선 및 실제 인증 회귀. 공유 Secret만으로 운영자 신원을 인정하지 않는다.
- 기존 보호 main/Environment를 우회하지 않는 별도 승인형 테스트 브랜치 배포 경로 및 기존 자격증명 사용 가능 여부 확인. 별도 관리 Secret이 없다면 신규 등록 승인 필요. 현 계정 Free 잔량, 격리 테스트 전용 Discord 대상, 전용 자원 정리 범위 확인 전 배포 금지.
- 실제 자연 Cron·DO 상태/재기동·ACK/중복/pending 원격 검증 NOT_RUN. 10-D는 SP-09와 독립. 운영 채택 금지, D-012 PROPOSED 유지.
