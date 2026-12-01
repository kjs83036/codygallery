# SP-04 pending 고아 객체 수거 최소 기능 — 2026-12-02 KST

- 기준 HEAD: `44f887e6080ab2f9a48e76476031849c2f65914f`. 커밋되지 않은 로컬 변경 검증이다.
- 기존 인증 `/__media`의 `collect_pending`은 종료 확인된 실패/선점 writer의 신규 세대 카탈로그·이미지 키만 수거한다. DO 트랜잭션으로 수거를 선점하고 정상 게시·이전 참조·손상 원장·구형 pending·실행 중 writer·중복 요청을 보호한다. `202 pending_gc_delete_accepted`는 삭제 요청 접수이며 전역 물리 삭제 완료가 아니다. 기존 pending·긴급 상태 및 공개 차단은 유지한다.
- 구현 전 신규 회귀 3건 **FAIL**(0/3 PASS, 미지원 action의 HTTP 400). 구현 후 [Worker TAP](worker.tap) **42/42 PASS**, [safe-shell TAP](safe-shell.tap) **14/14 PASS**; `node --check` 및 `git diff --check` 종료 코드 0. 신규 회귀는 공유 이미지 보호, stale 읽기 차단, 실패 재시도, writer/GC 경합, 인증 및 구형/손상 원장 거부를 포함한다.
- 실행 명령: `node --test --test-reporter=tap spikes/sp-04/gate-worker/tests/*.test.mjs`, `node --test --test-reporter=tap spikes/sp-04/safe-shell/tests/*.test.mjs`.
- 한계: 프로세스 강제 종료로 `writing`/`collecting`에 고정되면 안전 차단을 유지한다. 자동 pending 복구, 이전 세대 전체 GC, 실제 KV 삭제 전파·무료 한도·동일 t0 다지역 60초 검증은 NOT_RUN. 외부 쓰기/배포/결제 없음. 기존 Pages 80.469초/60초 FAIL과 aliases:null 차단 유지.

판정: 로컬 고아 객체 수거 및 회귀 PASS / 실제 전역 삭제·자동 복구 NOT_RUN / SP-04 IN_PROGRESS.
