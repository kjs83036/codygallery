# SP-04 결과 — 진행 중

## cdn-live-001 — 격리된 실제 Cloudflare Pages 배포 삭제 (2026-11-30 KST)

- Wrangler 4.169.1 인증·Pages 관리 권한을 확인하고 기존 `codygallery-sp01`은 보존한 채 신규 무료 `codygallery-sp04-20261130a`만 생성했다. [원시 증거 및 실행 기록](evidence/cdn-live-001/summary.md).
- V1 운영/preview 별도 배포와 V2 운영 교체 후, 실제 V1 노출 **60/60**, V2 상태 **80/80 PASS**. V1과 V2의 원격 성공 응답 SHA를 실제 fixture와 비교해 **140/140 일치**. 새 배포 초기에 TLS handshake로 첫 20/60 **FAIL**한 표본도 기록하고, 정상화 뒤 재측정했다.
- V1 운영 고유 배포 삭제 성공. 미리보기 V1은 활성 alias 때문에 일반 삭제 `8000035`가 발생해 해당 격리 배포에만 `--force`를 적용해 삭제. 이후 오래된 고유 URL과 preview 별칭은 HTTP **404**, 기본/최신 V2는 HTTP **200**: 4개 주소×4개 경로×5회 **80/80**, 본문 정확성 강화 후 재측정 **80/80 PASS**.
- 격리 Edge 브라우저 새 컨텍스트 및 같은 컨텍스트 새로고침 4개 주소×2조건×5회 **40/40 PASS**. HTML fallback을 안전한 응답으로 오인하지 않도록 CDN 검사기를 실제 V1/V2 fixture 본문 정확 일치로 강화했다. SP-04 관련 회귀 단위 **28/28 PASS**.
- `cf-cache-status`가 비어 있어 실제 CDN cache hit/miss와 타 PoP 검증은 **NOT_RUN**. 삭제 명령의 정확한 시간 기준 `t0` 미기록으로 max 60초 기준도 판정하지 않는다. 독립 외부망, 전체 원본 경로, 원격 발행 경합·장애/알림·정책(04-B/D/E/F), 운영 삭제 및 프로젝트 정리는 미검증. **SP-04 전체 IN_PROGRESS, 실제 공개 게이트 BLOCKED** 유지.

## local-block-001 (2026-11-30 KST)

- 초기 로컬 합성 [`test-results.xml`](evidence/local-block-001/test-results.xml) **10/10 PASS**. 후속 SP-03 통합 시 **11/11 PASS**로 회귀를 확장했다.
- 삭제 대상 URL 안전 차단 후 HTML/catalog 신규 요청 **각각 5/5 점검 상태**, 안전한 새 스냅샷 후 기존 URL 재노출 0, 발행 전 오류 상태에서도 5회 점검 유지.
- 오래된 발행 실행 거부·옛 활성 포인터 강제 복원 후 5회 점검, 안전 기록 누락/손상·쓰기 오류 때 fail-closed, 로컬 스냅샷 직접 URL 5회 404, 동시 활성화 시 같은 manifest에서 검증/제공을 확인. 독립 검토에서 발견한 **안전 기록 유실 후 프로세스 재시작 재노출** 위험을 해결하기 위해 기존 데이터가 있는 폴더의 빈 안전 기록 자동 재생성을 거부하고, 긴급 차단 쓰기 중 디렉터리 외부 `safety-pending`으로 재시작 후에도 점검 상태를 유지한다. 외부 최소 안전 세대 기록(`safety-anchor`)보다 오래된 정상 JSON 복원도 점검으로 전환하는 회귀 2개 PASS.
- **04-A/B/D/E 및 로컬 경로 일부 PASS**, 실제 CDN hit/miss·과거 배포 URL·객체 경로·복수 서버 fail-closed/운영 알림·정책/성능 반복 04-C/F는 **NOT_RUN**. 만료된 서비스 밖 복제본을 소급 삭제할 수 있다는 주장은 하지 않는다.
- SP-04 전체 **IN_PROGRESS**. 로컬 anchor와 ledger를 **같은 상위 디스크/백업 단위로 함께 롤백하는 경우**의 방지는 아직 검증되지 않았다. 독립적인 안전 저장소·원격 캐시 차단이 필요하다. 기존 [`cloud-002`](../sp-01/RESULT.md)에서 과거 Pages 고유 배포 URL이 계속 접근 가능함을 확인했으므로, **실제 원격 제거 게이트와 안전 복귀 경로가 검증되기 전에는 운영 공개를 허용할 수 없다.**

## 후속

2026-12-01 [SP-10 삭제 전 공급자 신원 게이트](../sp-10/evidence/provider-preflight-001/summary.md): 실제 Wrangler 읽기 전용 조회로 전용 Pages Production 3건의 이전 인벤토리 일치 확인. 공급자 API의 `canonical_deployment`·`latest_deployment`와 과거 alias 상세는 **BLOCKED/NOT_RUN**이므로 기존 고유 배포 삭제는 실행하지 않았다. 오류·경합·alias 누락을 차단하는 사전 게이트와 보호 환경의 GET 전용 실행 경로를 추가했다.

후속 [provider-preflight-002](../sp-10/evidence/provider-preflight-002/summary.md): 보호된 Cloudflare API GET이 사용자 승인 후 실행됐다. 현재 production·latest 전체 UUID 확인 **PASS**, 기존 과거 배포 2개의 alias 필드가 `null`이어서 alias 부재 **미확정/BLOCKED**. 원격 제거 재검증은 현재 canonical 6/6 정확 바이트, 구 고유 주소 12/12 HTTP 200으로 **제거 FAIL 유지**. 실제 삭제·purge·cache 전파/타 PoP는 NOT_RUN.

후속 [provider-preflight-003](../sp-10/evidence/provider-preflight-003/summary.md): 기존 로그인된 Edge Cloudflare UI에서 과거 Production 배포 전체 UUID, 환경 `main`, 사용자 설정 도메인 미등록을 독립 관찰. 과거 alias의 **미연결 증명은 여전히 BLOCKED**. 공급자 연속 두 GET의 상태 일치·경합 거부 게이트 구현, 원격 canonical 6/6 정확 바이트 및 과거 고유 주소 12/12 HTTP 200 재검증. **실제 삭제/차단 NOT_RUN**.

후속 [provider-preflight-004](../sp-10/evidence/provider-preflight-004/summary.md): 승인형 Cloudflare 공급자 프로젝트·배포 이중 GET **실제 2회 조회 PASS**, 두 스냅샷 일치, 현재 production ID 불변. 과거 두 배포의 `aliases:null`이 반복돼 별칭 부재 확인 **BLOCKED**. 삭제/원격 차단·복귀 **NOT_RUN**, SP-04 IN_PROGRESS 유지.

추가 [alias-scope-001](../sp-10/evidence/alias-scope-001/summary.md): 인증된 Wrangler CLI로 전용 Pages 프로젝트의 **Production 3건·Preview 0건·사용자 지정 도메인 0건**을 독립 확인. Preview/사용자 설정 도메인 경로는 `PASS_SCOPE_ONLY`, 전체 과거 alias 미연결은 여전히 **BLOCKED**. 삭제 전 게이트를 완화하거나 배포를 제거하지 않았다.

2026-12-01 [SP-10 고유 URL 제거 재검증](../sp-10/evidence/history-removal-002/summary.md): `codygallery-sp10-20261130a`의 현재 canonical은 **6/6 정확 바이트 PASS**, 과거 production 고유 URL 두 개는 **12/12 HTTP 200**으로 제거 게이트 **FAIL**. 리다이렉트 308은 제거 성공으로 오인하지 않도록 검증기를 보완했다. 기존 실험 배포에 삭제·purge 명령은 실행하지 않았다. 공급자 전체 UUID/alias와 현재 production을 재조회한 안전 게이트, 실제 삭제 `t0`, 타 PoP 확인은 여전히 미완료다.

SP-03 통합 실험에서 DB 변경 → 긴급 차단 → 이전 공개 HTTP `503` → 삭제 대상이 제외된 새 발행 → 로컬 HTTP `200`을 확인했다. SP-04 회귀 테스트에는 발행 중 진행하던 HTTP 응답이 끝날 때까지 긴급 차단이 대기하도록 한 단일 프로세스 경합 케이스를 추가하여 **11/11 PASS**했다. 사용자에게 이미 전달된 복제본과 실제 CDN을 소급 회수할 수 있다는 의미는 아니다.

폐기 가능한 별도 Cloudflare Pages 프로젝트에서 과거 preview·배포 URL을 포함한 통제 경로 목록과 캐시를 만들고, 삭제/차단·완료 전 공개 검증·일반 발행 중단·rollback·안전 게이트 오류/해제까지 케이스별 5회 이상 계측한다. 기존 증거용 배포를 삭제하거나 차단하지 않는다.

## remote-history-001/002 — 기존 실제 Pages URL 읽기 전용 확인 (2026-11-30 KST)

- [remote-history-002 원시 30회](evidence/remote-history-002/responses.csv) 및 [요약](evidence/remote-history-002/summary.md): 기존 `canonical`, `previous`, `then_current` 각각 `/gallery/`·`/images/card.svg` 5회 = 총 **30/30 HTTP 200**, 네트워크 오류 **0**. 두 이전 고유 배포 모두 `/gallery/` 5/5 HTTP 200 지속.
- `previous`의 이미지 `/images/card.svg`는 5/5 `200 text/html` fallback이므로 단순 status로 이미지 안전성 판정 불가. 모든 응답의 `Cache-Control`은 `public, max-age=0, must-revalidate`; `cf-cache-status`가 없으므로 **CDN hit/miss 미확인**.
- 첫 [remote-history-001](evidence/remote-history-001/responses.csv)은 응답 헤더 대소문자 처리 오류로 캐시 필드를 누락했다. 002에서 수정한 데이터로 재확인하고 원본은 보존했다.
- 기존 배포 읽기 전용: 실제 Cloudflare 인증/관리 작업이나 캐시 삭제는 **실행하지 않았다**. `Wrangler whoami` 확인 결과 **NOT_CONNECTED**, Edge Cloudflare 관리 접근 연결 미확인 → 신규 격리 Pages 프로젝트에 대한 실제 생성·배포·제거는 **BLOCKED_AUTH**. 기존 `codygallery-sp01` 프로젝트는 무변경.
- 독립 프로젝트용 V1 노출/V2 안전 합성 정적 fixture와 [CDN 조회 전용 검증기](cdn_gate_probe.py)를 준비했다. 인벤토리·marker·status·경로 보호 로컬 **26/26 PASS**([JUnit](evidence/remote-history-001/test-results.xml)); 실제 Cloudflare 새 프로젝트 HTTP 단계는 **NOT_RUN**. 상세 [리허설 절차와 안전 경계](CDN_RUNBOOK.md).
- **SP-04 전체 IN_PROGRESS.** 현재 확인한 것은 04-C의 구배포 URL 우회 위험이지 04-A~F 성공이 아니다. 외부 삭제를 보장하거나 `t_verified`를 산출하지 않았으며 실제 삭제 성공 판정은 보류한다.

## cdn-gated-removal-003 — 신규 격리 프로젝트 삭제·전파 시간 검증 (2026-12-01 KST)

- [원시 자료·시각·사전 게이트](evidence/cdn-gated-removal-003/summary.md): 이번에 만든 별도 무료 Pages `codygallery-sp04-1201safe`에서 V1→안전 V2 실제 배포. V1 고유 URL 최초 TLS 준비 실패 **20/40** 두 차례, V2 발표 후 기본/V1/V2 네 경로×5회 **60/60 PASS**. 정확한 대상·Preview 0건·원격 본문을 확인하는 읽기 전용 사전 게이트 **PASS_PRECHECK_ONLY**, 단위 9 PASS.
- 일반 Wrangler 삭제(사용자 확인, `--force` 없음)로 *이번에 만든* V1 UUID만 제거, 공급자 목록에서 V2만 잔존. 비대화형 첫 명령은 종료 코드 0임에도 실제 삭제되지 않아 FAIL 기록을 보존. 삭제 확정 `t0` 이후 원격 이전 URL 200이 재관측됐고 002/003 각 **46/60**, 이후 004/005 각 **60/60 PASS**(구 URL 404·안전 V2 200). 최초 전체 안전 `t_verified - t0` **80.469초**여서 **제안 max 60초 게이트 FAIL**. 경로별 HIT/MISS 미확정, 005 관측 CF-Ray **ICN 60건**.
- 이번 격리 배포에서의 **최종 과거 URL 제거 및 V2 유지 부분 PASS**는 기존 증거용 `codygallery-sp10-20261130a`의 `aliases:null`/고유 URL 제거 차단을 해소하지 않는다. 기존 증거 프로젝트·배포는 무변경, 신설 격리 프로젝트는 V2만 보존. 타 PoP·CDN 전역·삭제 경합·서비스 워커·운영 이미지 경로 및 정확한 60초 내 차단은 미완료. SP-04 전체 **IN_PROGRESS**, P1 공개 게이트 계속 보류.

## cdn-other-vantage-001 — GitHub Ubuntu MSP 원격 비교와 EOL 기대값 교정 (2026-12-01)

- [최초 MSP 60건 원시 결과](evidence/cdn-other-vantage-001/summary.md): GitHub [#46578011749](https://github.com/kjs83036/codygallery/actions/runs/46578011749)는 **20/60 FAIL**, 원시 파일 보존. 다른 네트워크 `CF-Ray MSP`, 과거 고유 URL 20/20 404, 기본·V2 고유 URL 40/40 HTTP 200이지만 CI의 LF 기대값과 Windows CRLF 업로드 실제 바이트 불일치로 `safe_fixture_mismatch` 발생. 저장된 응답 SHA를 **업로드 당시 CRLF 정확 바이트**와 대조해 60/60 동일성을 사후 확인했으나 이는 오프라인 재분석이며 CI PASS가 아니다.
- 검증기에 이번 신규 소유 격리 프로젝트만을 위한 명시적 `--deployed-eol crlf`를 추가하고 GitHub GET workflow에서 사용하도록 수정했다. 현재 `SP-04` 제안 최대 60초 조건 **FAIL**과 원본 Runner 실패 이력·기존 `aliases:null` 차단은 유지. 새로운 Runner 재검증 결과는 별도 기록한다.

## cdn-other-vantage-002 — 수정된 실제 GitHub Runner 원격 PASS (2026-12-01)

- [원시 SEA 60건과 실행 요약](evidence/cdn-other-vantage-002/summary.md): [GitHub #46578814402](https://github.com/kjs83036/codygallery/actions/runs/46578814402) `completed/success`, `main` `b45fdf5`. CF-Ray **SEA 60건**, canonical 20/20·최신 V2 고유 주소 20/20 안전 원문 SHA/바이트 일치, 기존 V1 고유 URL 20/20 HTTP 404로 **60/60 PASS**. 기존 서울 ICN 60/60 PASS와 독립된 공급자 경로 실증.
- MSP 첫 20/60 실패는 LF/CRLF 검증기 오차로 기록 유지, 이를 새로운 재실행 성공으로 소급하지 않는다. 실제 삭제 최초 전체 검증 **80.469초**이므로 max 60초 조건 **FAIL 유지**, 전역 모든 PoP·캐시 HIT/MISS·운영 이미지 경로·서비스 워커·기존 보존 Pages `aliases:null` 제거는 **NOT_RUN/BLOCKED**.

## do-gate-live-001~003 — 별도 무료 Workers + 강한 일관성 상태의 공개 차단 (2026-12-01)

- [구조·원시 실패·최종 결과](gate-worker/evidence/summary.md): 신규 합성 `cg-sp04-do-gate-1201` Worker와 SQLite Durable Object를 생성하고 요청별 상태 확인·`no-store`·초기 floor 없음 `503`·CAS 안전 세대를 구현했다. 001에서 안전 차단까지 **20/20·12.410초 PASS**했으나 v2 카탈로그 marker 오판으로 **15/20 FAIL**; 002에서는 secret 교체 직후 `403`으로 **FAIL** 기록을 유지.
- 003의 **6/6 PASS**: 기존 v2 20/20, 차단 `503` **20/20**, v2 재개 **20/20**, stale 세대 요청·현 세대에서 v1 rollback 각각 **409 거부**, 재점검 v2 **20/20**. `t_verified-t0` **11.906초**는 한 테스트 호출자의 네 경로×5회 검사 완료 시점이다. 이어 읽기 전용 원격 `generation=5` 검사도 **20/20 PASS**. Node 정책·Python 로직 테스트 각각 5 PASS.
- 신규 Worker는 기존 Pages와 다른 **실험용 공개 경로**다. 과거 정적 Pages 배포의 삭제 `t_verified-t0=80.469초`라는 **60초 기준 FAIL**을 재판정하지 않는다. 모든 PoP/브라우저/고유 버전 주소, Worker/DO 저장소 공동 rollback과 외부 신뢰 anchor, 실제 제품/이미지 저장소·운영 승인형 배포/Discord는 **NOT_RUN/BLOCKED**. SP-04 전체 **IN_PROGRESS**.
- [독립 GitHub Ubuntu 원시 GET](gate-worker/evidence/github-remote-001/summary.md)에서 **DFW 20/20 PASS**·정확한 안전 V2 SHA·세대 `5`를 확인했다([#46585880302](https://github.com/kjs83036/codygallery/actions/runs/46585880302), `completed/success`). 로컬 게이트 실증 뒤 추가된 읽기 전용 관측이며, 60초 안의 전 세계 동시 차단을 입증하지는 않는다.

## safe-shell-001 — 변하지 않는 정적 shell과 매 요청 매개 API (2026-12-01)

- [정적 후보·경계 검증](safe-shell/README.md): 작품 URL·제목·이미지 바이트가 없는 정적 `index.html`/CSS/JS 네 파일만 Worker Static Assets로 분리하고, 같은 origin의 `/api/catalog`·`/api/images/card.svg`는 `run_worker_first`로 Durable Object 최신 안전 세대 검사를 통과해야 한다. Worker 전단 캐시는 `cache.enabled:false`, API의 200/404/503은 `no-store`다. 합성 V1에는 임시 카드 1개·이미지가 있지만 **안전 V2 카탈로그는 비었고 오래된 이미지 경로는 404**를 반환하는 계약으로 분리했다.
- 안전 shell은 15초 주기와 focus/pageshow/visibility 복귀에서 `cache:no-store`로 다시 읽고, 503·네트워크/스키마/무결성 오류 시 이전 카드·이미지 DOM을 제거한다. 외부 링크 HTTPS `example.com` allowlist·`noopener noreferrer`, 이미지 동일 origin API 경로만 허용, XSS 텍스트·늦게 도착한 옛 응답 덮어쓰기 방지를 검증한다. [API 스키마](gate-worker/src/api-content.mjs)와 [정적 코드](safe-shell/public/index.html)는 제품 데이터가 아닌 합성 값만 사용한다.
- **현재 단계:** 로컬 Node/pytest·Wrangler 빌드 검증은 별도 테스트 결과를 따른다. 신규 Worker 버전 배포·실제 브라우저/별도 PoP HTTP·구 Pages URL의 보호 **NOT_RUN**. 앞서 삭제 실패·전파 **80.469초/60초 FAIL**, 기존 SP-10 증거 배포 `aliases:null` BLOCKED, 실제 독립 외부 floor·제품 이미지 스토리지 미구현 모두 유지. SP-04 전체 `IN_PROGRESS`, P1 공개 보류.

### safe-shell-002 — 합성 Worker 정적 shell·이미지 API 원격 결선

- [실제 배포·원시 응답](gate-worker/evidence/mediated-live-002/summary.md): `main` 필수 CI 성공 뒤 기존 소유 합성 Worker 새 버전에 정적 **4파일**만 업로드. `/api/catalog`과 `/api/images/card.svg`는 안전 DO 세대 5를 매 요청 조회한다. 첫 원격 배포 전파 001은 `/app.mjs`·`/api/catalog`가 처음 404여서 **28/30 FAIL**로 보존했고, 이어 002에서는 정적 shell 20/20 HTTP 200·안전 V2 빈 카탈로그 5/5 200·과거 이미지 5/5 404로 **30/30 PASS**(LAX). Worker 캐시 비활성·API `no-store` 확인.
- 과거 배포에서 직접 민감 데이터가 노출될 가능성은 정적 shell만으로 소급 제거하지 못하며, 실제 운영 배포물에는 사용자/작품 자료를 Worker 코드 또는 정적 바이트에 빌드하지 않아야 한다. 별도 PoP·브라우저·전환 중 경합·무료 할당 초과·외부 floor/제품 데이터 스토리지·이전 Pages URL의 기존 **60초 FAIL**은 남는다. P1 공개 게이트 **IN_PROGRESS**.

### safe-shell-003 — 독립 GitHub Ubuntu/MSP 매개 경로 실측

- [GitHub #46590630252 원시 두 결과](gate-worker/evidence/mediated-github-remote-001/summary.md): 보호 `main` `aebcb30`에서 기존 안전 DO GET **20/20 PASS**, 신규 정적 HTML/JS/CSS 20/20·V2 빈 카탈로그 5/5·옛 이미지 404 5/5로 **별도 MSP 30/30 PASS(합계 50/50)**. `CF-Ray MSP`, 세대5 동일, 삭제 marker 재노출 0건. 실제 Cloudflare 상태 변경 없이 GET만 수행.
- 앞선 최초 LAX 버전 전파 **28/30 FAIL**과 최종 LAX **30/30 PASS**, 신규 MSP **30/30 PASS**를 시간순으로 구분. 기존 Pages의 `t_verified-t0=80.469초/제안 60초 FAIL`, 전체 PoP·실제 사용자 데이터/이미지·오프호스트 floor·브라우저 E2E는 미해결. SP-04 전체 **IN_PROGRESS**.

### failclosed-audit-001 — DO 오류·안전 상태 변조 및 독립 원격 재검증

- [로컬·원격 원시 증거](gate-worker/evidence/failclosed-audit-001/summary.md): 실제 Worker 공개 함수에서 합성 DO 조회 실패·무효 상태·제어 인증·V1→차단→V2를 재현했다. 최초 비정상 `v1 generation=5/barrier=0`이 통과한 결함을 찾아 상태 불변식으로 수정, Node 최종 **22/22 PASS**, 관련 Python **20 PASS**, Wrangler `--dry-run` PASS. **실제 Cloudflare Worker 변경 배포 NOT_RUN**.
- [GitHub Ubuntu #46598065983](https://github.com/kjs83036/codygallery/actions/runs/46598065983) 안전 DO 20/20·정적 shell/매개 API 30/30 합계 **50/50 PASS**(`CF-Ray MSP`). [별도 격리 CDN #46598070174](evidence/cdn-cross-vantage-003/summary.md) 삭제 상태 **60/60 PASS**. 원격 검증은 변경 전 Worker/기존 Cloudflare 배포의 읽기 전용 상태 관찰이다.
- 기존 삭제 **80.469초/60초 FAIL**, `aliases:null` 차단, 실제 분산 t0·무료 한도 fail-closed·운영 사용자 데이터/이미지·독립 외부 floor·브라우저 E2E 미완료. SP-04 전체 `IN_PROGRESS`, P1 공개 보류.

### private-media-local-001 — 비공개 작품/이미지 보관과 DO 세대 결속 후보

- [로컬 원시 검증·경계](gate-worker/evidence/private-media-local-001/summary.md): 정적 작품 정보 없이 `PRIVATE_MEDIA`(실제 미연결)에서 현재 DO 세대에 해당하는 합성 카탈로그·이미지를 응답하도록 후보 계약을 구현했다. 카탈로그 세대가 뒤로 가거나 이미지가 목록에서 제거되면 각각 **503/404**, 이미지 해시·유형 오류와 저장소 장애는 **503**, 결과는 `no-store`. 127.0.0.1 HTTP에서 삭제/차단 전환을 검증했다.
- Worker·안전 shell Node **31/31 PASS**, 관련 Python **219/219 PASS**, Wrangler dry-run PASS. 운영 버킷/학생 데이터·이미지 게시/외부 URL/버킷 권한·실제 Cloudflare 배포는 **NOT_RUN**이며 SP-09 독립 외부 floor가 없어 공동 rollback 위험은 계속 남는다. 기존 Pages **80.469초/60초 FAIL**, SP-04 전체 `IN_PROGRESS`.

### media-ui-local-002 — 비공개 매개 카탈로그·이미지의 카드 UI 연결 (2026-12-01 KST)

- [로컬 구현·증거](gate-worker/evidence/media-ui-local-002/summary.md): 기존 네 정적 파일로 운영하는 합성 shell의 기본 `/api/catalog`는 유지하며 `/?private-media=1`에서 `/api/media/catalog` 응답의 세대/항목/이미지 경로를 엄격하게 검증한다. HTTP 503·잘못된 응답 시 기존 카드 즉시 제거. **안전 shell Node 14/14, 비공개 Worker 9/9 PASS**; 실제 Cloudflare 배포·R2 객체·브라우저 E2E는 `NOT_RUN`.
- Edge의 실제 R2 계정 화면에 구독 활성화가 필요하고 사용량 기반 과금·자동 갱신 조건이 표시됐다. 기존 비용 경계에 따라 구독/버킷 생성은 `BLOCKED_ACCOUNT_SUBSCRIPTION`. 기존 80.469초/60초 FAIL·SP-09 독립 원장·동일 t0 다지역 전파·제품 UI 실제 완성은 미충족으로 SP-04 전체 `IN_PROGRESS`.

### kv-free-adapter-001 — 무과금 Workers KV 비공개 이미지 읽기 후보 (2026-12-01)

- [PR #41](https://github.com/kjs83036/codygallery/pull/41) 병합: 기존 R2 미디어 읽기 계약과 DO 세대/이미지 해시 검증을 재사용하여 Workers KV Free의 `getWithMetadata`도 연결 가능하도록 변경했다. 실제 `127.0.0.1` HTTP·삭제/차단/경합 및 KV 오류 503·삭제 404를 포함한 Worker Node **23/23 PASS**, 안전 shell **14/14 PASS**. Free KV namespace 생성·실제 배포·이미지 업로드·제품 브라우저 E2E는 **NOT_RUN**.
- 공식 [KV Free 가격/초과 오류](https://developers.cloudflare.com/kv/platform/pricing/)와 [KV Free 한도](https://developers.cloudflare.com/kv/platform/limits/), [최대 60초 이상 오래된 읽기](https://developers.cloudflare.com/kv/concepts/how-kv-works/)를 확인했다. **우선 후보**이지만 쓰기/삭제와 DO 세대 선행 원자 갱신, 실제 계정의 무과금 개설 여부·과금 경계·글로벌 동시 차단 검증 전에는 최종 저장소 **PROPOSED**. [D-010](../../docs/DECISIONS.md).
- 기존 Pages 고유 URL의 첫 전체 제거 확인은 t0+80.469초로 **제안 60초 기준 FAIL**. 이 시각은 실제 노출 종료 확정 시각이 아니다. 구 URL은 별도의 도메인·배포 이력 경로로 Worker 게이트를 우회할 수 있으므로 실제 삭제·이전 자산 완전 차단·동일 t0 복수 PoP 시험은 **NOT_RUN**, SP-04 전체 `IN_PROGRESS` 유지. D-002에 따라 R2 활성화 금지.

### kv-mutation-local-001 — 무료 KV 이미지 등록·교체·긴급 차단의 안전 세대 계약

- [로컬·독립 QA 증거](gate-worker/evidence/kv-mutation-local-001/summary.md): [PR #47](https://github.com/kjs83036/codygallery/pull/47) CI 성공·main 병합. DO에 blocked+pending 세대를 먼저 원자 기록하고 KV 세대별 이미지/카탈로그를 쓴 뒤 검증된 최신 DO 상태·카탈로그 SHA와 결속하여 게시한다. 기존 카드 누락·대기 중 공개·같은 세대 KV 조작에 의한 삭제 카드 재노출 **3개 결함을 독립 재현·수정 후 재검증**, 모든 의심 응답 503. 긴급 차단은 진행 중인 writer의 게시를 409로 거부하고 `202 emergency_blocked`로 **공개 차단만 기록**, 실제 객체 물리 삭제 성공으로 표시하지 않는다.
- Node Worker **39 PASS**, safe-shell **14 PASS**; 실제 Cloudflare KV Free namespace 바인딩/DO 런타임·일일 용량 및 무료 청구 경계, pending 복구·GC, 동일 t0 다지역 60초/과거 Pages 배포 고유 URL·제품 브라우저는 **NOT_RUN**. 기존 `80.469초/60초 FAIL`, D-010 `PROPOSED`, R2 `BLOCKED_ACCOUNT_SUBSCRIPTION` 유지. SP-04 전체 `IN_PROGRESS`.

### pending-gc-local-001 — 실패한 발행의 고아 객체 수거

- [로컬 검증 및 원시 TAP](gate-worker/evidence/pending-gc-local-001/summary.md): 종료 확인된 실패/선점 writer의 신규 세대 KV 카탈로그와 이미지 키만 인증된 `collect_pending`으로 수거한다. 기존 참조·정상 게시·진행 중 writer·중복 GC·손상 원장 보호 및 실패 재시도 검증. 공개 차단·pending·긴급 상태 유지, `202`는 삭제 요청 접수만 의미한다.
- 구현 전 신규 회귀 3 FAIL, 구현 후 Worker **42/42 PASS**, safe-shell **14/14 PASS**, 구문·diff 검사 PASS. 실제 KV 전역 삭제·강제 종료 후 자동 pending 복구·동일 t0 60초 실증은 NOT_RUN; 이전 Pages 80.469초/60초 FAIL 유지. 외부 Cloudflare 쓰기 및 결제 없음. SP-04 IN_PROGRESS.

### kv-policy-readonly-20261202 — 무과금 정책 재확인

- [Cloudflare 공식 KV/Workers 가격·한도 재조회](gate-worker/evidence/kv-policy-readonly-20261202/summary.md): Workers Free의 KV 기본 일일 읽기·쓰기·삭제·목록 및 저장 한도와 초과 실패 동작을 확인했다. **현재 사용자 계정에서 KV namespace를 실제로 추가해도 카드 등록·유료 구독·초과 청구 없이 실행 가능한지 여부는 NOT_RUN**이다. 신규 자원·유료 전환/과금·기존 증거 환경 변경 없음. D-002 유지, D-010 PROPOSED, SP-04 IN_PROGRESS.
