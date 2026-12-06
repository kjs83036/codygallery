# 10-D 무비밀 승인 증거 전용 작업 — 2026-12-06 KST

기준 `c39cd36`, 원격 기준 `de1ae4e`. 사용자 제공 임시 Individual Workers Editor는 기존 `cg-sp10-synthetic-cron-probe` 전용으로 `sp10-cron-isolated-test`에 등록되었으며 2026-12-06 23:59 KST 만료 예정. 토큰의 실제 권한 범위는 별도 증빙 대상이며 이번 작업은 토큰을 사용하지 않는다.

## 검토 범위 및 실패 시 처리

- 기존 push preflight 이후 별도 `approval-evidence-only` job만 Environment 29690720327의 수동 승인을 기다린다. 이것은 **승인 증거 확인이며 배포 승인이 아니다**. 정확한 저장소/브랜치/push/최초 시도 및 SHA/checkout을 대조한다. 기존 승인 검증기가 공식 GitHub GET으로 run/attempt/현재 HEAD/환경 이름 및 고정 ID/정책/승인자 login 및 ID/승인 이력을 검증한다. 승인 이력 부재 또는 재실행, API 오류, 불일치 시 종료 코드 2로 중단한다.
- 보호 job에는 GitHub 자동 발급 읽기 전용 토큰만 명시적 전달(Contents/Actions read). Environment Secret 참조, Cloudflare 호출, Discord 발송, OIDC, 외부 공급자 쓰기 단계 없음. 기존 배포용 비활성 템플릿은 유지. 기존 Worker 코드/Cron/DO/Pages/비공개 설정은 변경하지 않는다.
- 실패 시 작업 종료, 증거 보존, 재실행으로 이전 승인 재사용 금지. 승인 대기 상태는 거절/취소 가능하나 이번 작업에서 승인·거절·취소하지 않는다. 원격 변경이 없는 검증이므로 Worker 롤백 불필요. 실제 업데이트는 기존 버전 `0e29303a`의 원장 호환성 및 복원 계획, 현재 Free 잔량, 실제 관리 호출자 인증 및 안전한 합성 장애 대역/테스트 채널 경계 검증 전 연결 금지. 기존 [재사용 체크리스트](../reuse-readiness-20261206/summary.md) 유지. 임시 자격증명 만료·폐기 별도 소유자 조치.

## 로컬 검증

- Python 관련 128 PASS, Node 24 PASS, Free 설정 검사 PASS. 현재 보호 작업의 승인 이력 부재, 다른 job/시도/SHA 및 Environment ID 변경을 거부하는 대역 검사 포함. 원격 실제 승인 결과는 별도 증거이며 로컬 PASS로 대체하지 않는다.
- 10-D 실제 통합 검증 BLOCKED: 실제 관리 호출자 인증/안전한 장애 대역 및 롤백 근거 미확인. 10-C SP-09 독립 신뢰 하한 및 실제 DB/제품 검증 의존 유지. SP-10 IN_PROGRESS.
