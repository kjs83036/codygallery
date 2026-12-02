# SP-10 10-D — Cloudflare Workers Free Cron 감시 후보 (미배포)

## 목적·결정 경계

현재 Windows **개발 PC는 운영 대상이 아님**([D-011](../../../docs/DECISIONS.md)). GitHub Actions의 `schedule` 발화는 2026-12-02 09:46 KST까지 **0건**이지만 수동 `workflow_dispatch`는 성공한다. GitHub 외부에서 안정적으로 실행할 수 있는 **무료 서버 측 대안 후보**를 분리해 검증한다. 아직 서비스 운영·Cloudflare 배포 승인이 아니다.

관련 결정: [D-012](../../../docs/DECISIONS.md) **PROPOSED**.

## 격리·미디어 및 상태 설계

- 현재 SP-10 전용 **합성 Pages canonical** `https://codygallery-sp10-20261130a.pages.dev/`만 HTTPS GET. 다른 URL/학생 사이트·실제 운영 계정/DB를 탐색하지 않는다. 두 번의 읽기 전용 검사 간격 2초; 명시적 `User-Agent`·캐시 우회·리다이렉트 차단·10초 timeout·최대 32KiB 바이트·고정 SHA-256으로 판정. `pages.dev`의 기본 Python 자동화 User-Agent 403 관찰은 [사전 게이트 검증](../evidence/cron-free-preflight-20261202/summary.md)에 기록했다.
- Cron `17,47 * * * *`(UTC) — 한 시간에 두 번, 하루 최대 48번. 2회 결과가 불일치하면 미확정으로 처리하고 Discord 알림을 보내지 않는다.
- 같은 Durable Object의 **SQLite 저장소**에 정상/장애 상태와 알림 선점 기록을 지속. 최초 정상·동일 상태·오래된 이벤트는 무발송, 두 번 연속 이상 응답·복구만 상태 전환으로 통지. Discord URL은 공식 `discord.com` webhook 경로·HTTPS만 수락, `wait=true` 메시지 ID ACK만 확인.
- ACK 후 최종 상태 기록 이전에 실패하면 중복 가능성이 있으므로 **불확정 발송은 `pending`에 남기고 자동 재발송하지 않는다**. 운영자가 채널 전송 여부를 확인한 뒤 안전 해소 절차를 정의해야 한다. ACK 실패/429/네트워크 장애 후 자동 회복은 **미완료**, 실제 운영 감시로 채택할 수 없다.
- 외부 HTTP 엔드포인트 없음(`workers_dev:false`, `preview_urls:false`, 일반 `fetch` 404). 기존 SP-04 Worker·DO, Pages, GitHub Secret, AWS/Neon과 **완전히 분리된 합성 후보**다.

## 비용·배포 차단

Cloudflare 공식 [Workers Free 제한](https://developers.cloudflare.com/workers/platform/limits/)은 계정당 Cron 5개, 작업 호출 10ms CPU, 하루 100,000 Worker 요청이다. [SQLite DO Free](https://developers.cloudflare.com/durable-objects/platform/pricing/)도 무료 사용량 한도가 있다. **2026-12-02 실제 계정 UI에서 Workers Free 월 US$0/현재 요금제, 기존 Worker 1개·Cron 0/5 확인**([읽기 전용 계정 검증](../evidence/cloudflare-free-account-20261202/summary.md)). 최대 일 48회 예약, 합성 GET 최대 96회이며 실제 사용량·CPU/DO 한도는 별도 검증해야 한다. **Workers Paid 전환·카드·구독·초과 청구를 수반하는 작업은 절대 실행하지 않는다.**

실배포 전 확인 중 (1) 현재 계정 Workers **Free**, (2) Cron **0/5**, (3) 별도 Worker ID `cg-sp10-synthetic-cron-probe`는 [검증](../verify_free_cron_config.py) 완료. (4) GitHub 저장소 `DISCORD_WEBHOOK_URL`과 기존 승인 환경 `sp10-pages-probe`의 Pages 쓰기 토큰 이름만 확인했으며 값 조회·복사는 하지 않는다. [수동 승인형 배포 워크플로](../../../.github/workflows/sp10-cron-free-deploy.yml)는 보호 `main`의 필수 CI와 기존 환경 리뷰를 유지한다. 최초 [배포 #46786094926](../evidence/cron-free-deploy-fail-20261202/summary.md)은 Wrangler 단계 FAIL·Worker 미존재, [권한 원인 확인](../evidence/cron-token-scope-20261202/summary.md)에서 Pages Write 전용 토큰은 Workers Scripts 권한이 없는 것으로 확인했다. 기존 Pages token은 보존하고 Cron 배포만 **새 전용 Environment Secret `SP10_CLOUDFLARE_WORKERS_API_TOKEN`**을 사용하도록 분리했다. 전용 토큰 사용자 생성·등록 `BLOCKED_USER_AUTHORIZATION`. (5) Workers 신규 생성 권한·CPU·원격 DO 지속·ACK 유실·수동 재개·정상/장애/복구 실증은 미완료. **비밀값 원문을 추출하거나 로컬 파일/공개 Git에 복제하지 않는다.** 실제 운영 검증은 `NOT_RUN`.

## 실행·검증 증거

Node 기본 테스트 `node --test spikes/sp-10/cron-worker/tests/monitor.test.mjs`는 외부 API·비밀값·운영 데이터 없이 수행한다. Wrangler 4.170.0의 `deploy --dry-run`은 SQLite DO 바인딩을 포함한 번들 빌드가 성공했으며 **원격 배포되지 않았다**. `wrangler dev --test-scheduled --local`로 가짜 webhook 입력값과 함께 루프백 `/__scheduled` 200, 외부 공개 엔드포인트는 404 확인. 시뮬레이터의 200은 실제 Cloudflare Cron 자동 실행이나 실제 Discord 전송의 증거가 아니다.

[검증 결과](../evidence/cron-free-local-20261202/summary.md). SP-10 전체 상태는 `IN_PROGRESS`다.
