# SP-10 10-D — Cloudflare Workers Free Cron 감시 후보 (자동 발화 관측·운영 알림 미검증)

## 목적·결정 경계

현재 Windows **개발 PC는 운영 대상이 아님**([D-011](../../../docs/DECISIONS.md)). GitHub Actions의 `schedule` 발화는 2026-12-02 09:46 KST까지 **0건**이지만 수동 `workflow_dispatch`는 성공한다. 별도 무료 서버 측 Cron 후보의 격리 합성 Worker를 사용자 승인으로 배포한 뒤, **Cloudflare Worker 자연 실행 3회 및 DO 저장소 접근**을 실측했다([원격 증거](../evidence/cron-free-automatic-20261202/summary.md)). 개별 원장 값·운영 감시 채택은 아직 미검증이다.

관련 결정: [D-012](../../../docs/DECISIONS.md) **PROPOSED**.

## 격리·미디어 및 상태 설계

- 현재 SP-10 전용 **합성 Pages canonical** `https://codygallery-sp10-20261130a.pages.dev/`만 HTTPS GET. 다른 URL/학생 사이트·실제 운영 계정/DB를 탐색하지 않는다. 두 번의 읽기 전용 검사 간격 2초; 명시적 `User-Agent`·캐시 우회·리다이렉트 차단·10초 timeout·최대 32KiB 바이트·고정 SHA-256으로 판정. `pages.dev`의 기본 Python 자동화 User-Agent 403 관찰은 [사전 게이트 검증](../evidence/cron-free-preflight-20261202/summary.md)에 기록했다.
- Cron `17,47 * * * *`(UTC) — 한 시간에 두 번, 하루 최대 48번. 2회 결과가 불일치하면 미확정으로 처리하고 Discord 알림을 보내지 않는다.
- 같은 Durable Object의 **SQLite 저장소**에 정상/장애 상태와 알림 선점 기록을 지속. 최초 정상·동일 상태·오래된 이벤트는 무발송, 두 번 연속 이상 응답·복구만 상태 전환으로 통지. Discord URL은 공식 `discord.com` webhook 경로·HTTPS만 수락, `wait=true` 메시지 ID ACK만 확인.
- ACK 후 최종 상태 기록 이전에 실패하면 중복 가능성이 있으므로 **불확정 발송은 `pending`에 남기고 자동 재발송하지 않는다**. 비공개 DO RPC `reconcileReviewedPending` 로컬 후보는 정확한 pending 사건에 대해 운영자·검토 시각과 Discord 메시지 ID 또는 수동 장애 조치 근거를 남긴 뒤 재발송 없이 상태를 해소한다. **관리자 인증·읽기 RPC는 로컬 구현·검증했고 실제 원격 호출자는 미결선·원격 미배포**다. ACK 실패/429/네트워크 장애 후 자동 회복도 **미완료**이므로 실제 운영 감시로 채택할 수 없다.
- 외부 HTTP 엔드포인트 없음(`workers_dev:false`, `preview_urls:false`, 일반 `fetch` 404). 기존 SP-04 Worker·DO, Pages, GitHub Secret, AWS/Neon과 **완전히 분리된 합성 후보**다.

## 비용·배포 차단

Cloudflare 공식 [Workers Free 제한](https://developers.cloudflare.com/workers/platform/limits/)은 계정당 Cron 5개, 작업 호출 10ms CPU, 하루 100,000 Worker 요청이다. [SQLite DO Free](https://developers.cloudflare.com/durable-objects/platform/pricing/)도 무료 사용량 한도가 있다. **2026-12-02 실제 계정 UI에서 Workers Free 월 US$0/현재 요금제, 기존 Worker 1개·Cron 0/5 확인**([읽기 전용 계정 검증](../evidence/cloudflare-free-account-20261202/summary.md)). 최대 일 48회 예약, 합성 GET 최대 96회이며 실제 사용량·CPU/DO 한도는 별도 검증해야 한다. **Workers Paid 전환·카드·구독·초과 청구를 수반하는 작업은 절대 실행하지 않는다.**

최초 [배포 #46786094926](../evidence/cron-free-deploy-fail-20261202/summary.md)은 기존 **Pages Write 전용 토큰에 Workers 권한이 없어 FAIL**했고, [권한 원인](../evidence/cron-token-scope-20261202/summary.md)을 확인했다. 기존 Pages token을 보존하고 Cron 배포만 별도 보호 환경 Secret `SP10_CLOUDFLARE_WORKERS_API_TOKEN`으로 분리했다. **2026-12-02 [승인 배포 #46790679341](../evidence/cron-free-remote-deploy-20261202/summary.md) PASS**: 기존 Cloudflare Free 계정에 전용 `cg-sp10-synthetic-cron-probe` 1개·Cron `17,47 * * * *` 트리거 1개·SQLite DO 바인딩·비공개 Discord Secret을 생성하고 최종 Worker 버전 `0e29303a` 확인. [후속 자연 발화](../evidence/cron-free-automatic-20261202/summary.md)는 3회·DO 읽기 2/쓰기 3·오류 0 **PASS**, 실제 원장 값·장애/복구 Discord ACK·장기 비용·pending 원격 재개는 미검증이다. 운영 채택은 여전히 `PROPOSED`. **비밀값 원문을 추출하거나 로컬 파일/공개 Git에 복제하지 않는다.**

## 실행·검증 증거

Node 기본 테스트 `node --test spikes/sp-10/cron-worker/tests/monitor.test.mjs`는 외부 API·비밀값·운영 데이터 없이 **19/19 PASS**했다. Wrangler 4.170.0의 `deploy --dry-run`은 SQLite DO 바인딩을 포함한 번들 빌드가 성공했으며 **새 코드가 원격 배포되지 않았다**. 이전 `wrangler dev --test-scheduled --local` 시뮬레이션은 별도 역사적 증거로, 현재 자동 발화는 Cloudflare 원격 실측으로 구분한다.

[초기 로컬 검증](../evidence/cron-free-local-20261202/summary.md) · [자연 발화/수동 복구 후보](../evidence/cron-free-automatic-20261202/summary.md). SP-10 전체 상태는 `IN_PROGRESS`다.

## 비공개 관리자 호출 (2026-12-05 로컬 후보)

- 승인된 호출자 Worker의 service binding만 `service: cg-sp10-synthetic-cron-probe`, `entrypoint: MonitorAdmin`으로 연결한다. 모니터 Worker의 공개 URL/route 및 직접 DO 바인딩 추가는 금지한다.
- 호출 계약: `env.MONITOR_ADMIN.readState(env.SP10_MONITOR_ADMIN_SECRET, identityEvidence)` / `env.MONITOR_ADMIN.reconcile(env.SP10_MONITOR_ADMIN_SECRET, review, identityEvidence)`. 별도 보호 Secret은 32바이트 이상의 암호학적 난수를 base64url로 생성하여 43~128자 형식으로 보관한다. 기존 Discord/Cloudflare 토큰을 재사용하지 않는다. 호출자도 승인된 비밀 저장소에서만 전달하며 요청·응답/로그에 자격증명을 기록하지 않는다. 공유 Secret은 호출자 인증이지 개별 운영자 신원 증명이 아니므로 실제 호출자는 운영자 인증 및 reviewer 신원 결속을 별도로 보장해야 한다. 검토 증거에는 비밀값 대신 비민감 참조만 사용한다.
- `readState`는 미초기화 `NOT_INITIALIZED` 또는 검증된 health/lastAt/lastAlertAt/pending/보존된 reviewCount만 반환한다. 진행 중 ACK에 대한 검토는 `BLOCKED_BUSY`, 미확정 발송은 기존 수동 검토 계약을 유지한다.
- 기존 승인형 배포 환경 `sp10-pages-probe`에 별도 Secret 이름의 형식 검사·주입 경로를 추가했다. 실제 Secret 등록 및 호출자 결선/원격 검증은 별도 승인 전 실행하지 않는다.
- 로컬 검증: 기존 Node 회귀 명령과 `node --test --test-timeout=30000 spikes/sp-10/cron-worker/tests/runtime.test.mjs` (기존 Wrangler 패키지의 `package.json` 위치를 `SP10_WRANGLER_PACKAGE`로 지정). 신규 의존성 설치 없이 캐시된 런타임을 사용했다. [검증 기록](../evidence/monitor-admin-local-20261205/summary.md). 원격 검증과 구분한다.

- 2026-12-05 후속: 실제 신원 검증 방식 미정이므로 배포용 RPC는 올바른 공유 Secret이어도 기본 차단한다. 신뢰된 검증 함수는 요청에서 주입할 수 없으며 검증된 subject만 reviewer로 결속한다. 임의 reviewer 입력은 거부한다. 로컬 대역만 검증했고 실제 인증 결선 전 원격 실행 금지. [증거](../evidence/identity-preflight-local-20261205/summary.md).
