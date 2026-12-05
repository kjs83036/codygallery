# 10-D 기존 합성 Worker 재사용 준비 — 2026-12-06 KST

기준 `fb149fb`. G-002/T-003, D-002/009/011 유지, D-012 PROPOSED. 이번에는 로컬 Git 및 기존 기록만 대조했다. 외부 재조회, Secret/토큰 열람, 발송, 권한 변경, 배포 없음.

## 증거와 판정

- [2026-12-02 배포](../cron-free-remote-deploy-20261202/summary.md): 승인형 run 46790679341/job 143152103921, CI 46788931397, 원본 `f2d6cd0a941687f080e6033566fd6bab43849c53`, 최종 버전 `0e29303a-f105-47e8-ae7d-6c40d084e55b`. 실제 `git show` 원본의 wrangler.jsonc와 monitor.mjs 대조: Worker `cg-sp10-synthetic-cron-probe`, 비공개 설정, `ALERT_STATE/AlarmState`, 고정 합성 Pages `https://codygallery-sp10-20261130a.pages.dev/` 및 SHA-256 `1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd`. [실발화](../cron-free-automatic-20261202/summary.md) 3회, 해당 호스트 2xx 6회, DO 3회/읽기 2/쓰기 3. 이는 배포 출처 및 과거 관측이지 현재 원격 번들의 독립 digest 검증은 아니다.
- 이전 세션의 버전/바인딩 GET에서 최종 버전 100%와 동일 DO 및 Discord Secret 이름 확인, 관리자 Secret 없음. 이번 사용자 제공 닷의 Edge 확인: workers.dev/Preview OFF, 맞춤 도메인/라우트 없음, Cron `17,47 * * * *` 성공, 관측 당시 일일 요청 34/100000. 사용자 확인: 기존 Discord 목적지 `코갤_테스트`. 웹훅 원문/발송 확인 아님. 당시 Free 계정(12월 2일) 및 현재 요청 지표는 활용하되 현재 계정 전체 DO/CPU/Cron 슬롯/청구 상태의 증명으로 확대하지 않는다.
- [토큰 범위 기록](../cron-token-scope-20261202/summary.md): 기존 Pages Write 전용은 실패, 별도 Worker 자격증명으로 최초 생성 성공. 개별 기존 Worker Editor로 축소하는 것은 후속 검토였으며 완료 증거 없음. [격리 환경 조회](../isolated-solo-policy-20261206/summary.md): Secrets 0, 기존 OAuth 광범위 권한. 기존 Worker 전용 최소 권한 미증명. 별도 관리 인증도 미결선.
- [승인 검증기](../github-approval-verifier-local-20261206/summary.md): 로컬 구현, 사용자 제공 실제 GET에서 run 47542807566 `approval_history_missing` 거부, 승인 대기 0건. 이는 preflight 성공과 승인 분리의 증거이며 승인 발행/실배포 허가가 아니다.

## 최단 경로 — 기존 자원 유지

- 무배포: 기존 버전/설정/합성 대상 출처, 자연 Cron·정상 요청·DO 메트릭, 테스트 채널 사용자 확인 및 무료 요청 표본을 재사용한다. 필요 시 계정 Free/잔량·대상 원본과 장기 자연 발화의 현재 읽기 증거만 보강한다. 메트릭으로 DO 원장 내용, 재기동 지속성, 실제 ACK/중복/pending을 추정하지 않는다.
- 변경 필수: 원본 `f2d6cd0` worker.mjs에는 MonitorAdmin/readState/reconcile RPC가 없고, 현 로컬 후보는 인증 검증기 미주입으로 기본 차단한다. 승인 기록과 실제 호출자 신원은 별개다. 신뢰된 호출자 결선 및 안전한 격리 장애 대역을 설계하고, 기존 Worker 하나만 대상으로 별도 승인형 업데이트를 준비한다. 기존 Pages 배포를 장애 유발용으로 수정하지 않는다. 테스트 대역과 추가 호출자 자원/권한이 필요하다면 별도 승인 없이는 진행하지 않는다. 현재 배포 금지.
- 롤백 기준: 기존 버전 `0e29303a-f105-47e8-ae7d-6c40d084e55b` 100%, 기존 Cron/비공개 설정/바인딩 및 Pages digest를 보존한다. 업데이트 전에 원장 호환성·기존 버전의 pending 처리 한계·Secret/트리거/DO 상태의 비버전성·실제 롤백 권한을 증명해야 한다. 버전 롤백만으로 DO 상태/Secret/트리거가 복원된다고 가정하지 않는다. 호환성·안전한 원장 복구·정확한 대상 복구가 불명확하면 배포 시작 금지; 실패 시 신규 작업 정지, 증거 보존, 승인된 복구만 수행. DO 삭제/초기화, Pages 쓰기, 다른 Worker 변경 금지.

## 승인자 포함 실행 전 체크리스트 (현재 모두 외부 실행 금지)

- [x] 기존 원격 버전과 배포 기록, 로컬 원본 대조. [x] 사용자/닷의 격리·채널 관측 별도 기록.
- [ ] 기존 해당 Worker 단독 Editor 자격증명과 만료/회수 및 실제 업데이트/롤백 범위 증빙. 계정 단위 OAuth/기존 main 환경 자격증명 재사용 금지.
- [ ] 실제 현재 Free/잔량(계정 합산 요청, DO 읽기/쓰기/저장/기간, CPU, Cron, 청구), 정리 범위 및 안전한 격리 장애 대역 확인.
- [ ] 실제 호출자 신원 검증기·reviewer 결속, 관리 RPC/Secret 및 별도 호출자 자원 필요 여부 확인; 신원/Secret 신규 생성은 별도 승인.
- [ ] 검토된 SHA 및 정확한 workflow·환경·run/attempt 결속, `kjs83036` 수동 승인(동일 실행자 허용), 관리자 우회 OFF. `verify_github_approval.py`의 실제 GET 승인 증거 성공 필요. 최초 시도만, 승인 이력 없는 CI나 합성 증거로 대체 금지. 현재 보호 job은 비활성, 이를 활성화하거나 푸시하는 것도 별도 승인 필요.
- [ ] 롤백/원장 호환 검증 및 실행 직전 HEAD·버전·정책 재검증. 승인 후에만 기존 Worker 한정 변경. 별도 실제 Cron 장애→복구 ACK, 중복 억제, pending 검토 및 재기동 전후 원장 증거, 무료 한도 검증. 운영 채택 별도.

## 최소 승인 요청 (제안, 이번에는 실행하지 않음)

먼저 소유자가 기존 토큰의 값 없는 권한 정책 증빙(개별 Worker 정확한 이름, Editor, 계정 범위 아님, 유효기간 및 폐기 가능 여부)만 확인한다. 증빙이 없거나 기존 토큰이 광범위하면 다음 한정 요청: 기존 `cg-sp10-synthetic-cron-probe`만 Individual Workers Editor 임시 자격증명, 최대 24시간 또는 검증 종료 중 빠른 시점까지, GitHub `kjs83036/codygallery`의 `sp10-cron-isolated-test` Environment에 전용 Secret 이름 `SP10_CLOUDFLARE_WORKERS_API_TOKEN`으로 소유자가 직접 등록. 원문을 대화/파일에 전달하지 않음. 등록 전 Editor가 필요한 작업(기존 버전 업로드/활성화/롤백, 필요한 경우 Secret 변경)의 실제 허용 범위를 확인하며 불충분하면 중단; Admin/계정 전체 권한으로 확대하지 않음. 검증 종료/실패 즉시 토큰 폐기 및 해당 Environment 등록 제거, 기존 main 자격증명/Worker/DO/Pages/Discord 유지. 새 관리 Secret/호출자/보호 job/장애 발송은 이 승인만으로 허용하지 않는다. 운영 영향 없음은 범위·대상 확인 후에만 판정한다. 무료 범위 밖 작업 금지.

10-D IN_PROGRESS/BLOCKED_EXTERNAL_SCOPE, 10-C SP-09 독립 오프호스트 신뢰 하한·키·복구와 실제 DB 신원/제품 스키마/CDN 별도 의존, SP-10 IN_PROGRESS. 다른 SP 착수 없음.
