# SP-10 10-D — GitHub 승인형 Cloudflare Workers Free Cron 실제 격리 배포 (2026-12-02 KST)

## 배포·권한 범위

- 대상은 실제 제품/학생 제출이 아닌 **전용 비공개 합성 Worker** `cg-sp10-synthetic-cron-probe`. 기존 합성 Pages `https://codygallery-sp10-20261130a.pages.dev/`만 GET하며 새로운 공개 Worker 도메인/라우트가 없다. `SP10_CLOUDFLARE_WORKERS_API_TOKEN`은 기존 Pages 쓰기 토큰과 별도이며 GitHub Environment `sp10-pages-probe`에서만 주입된다. 토큰/웹훅 원문은 조회·출력하지 않았다.
- 사용자의 두 번째 GitHub 환경 승인 후 [Actions 배포 #46790679341](https://github.com/kjs83036/codygallery/actions/runs/46790679341)를 실행했다. `ci_run_id=46788931397`, 보호된 `main` SHA `f2d6cd0a941687f080e6033566fd6bab43849c53`. [필수 CI #46788931397](https://github.com/kjs83036/codygallery/actions/runs/46788931397)은 `completed/success`이고 커밋 일치. GitHub 배포 실행은 `2026-12-02 01:56:31 UTC` **preflight/deploy 두 job success**.

## 원격 증거 (PASS_REMOTE_DEPLOY_ONLY)

- Actions 배포 job `143152103921`: `main` HEAD 재검사, 보호 환경 Secret 존재 검사, `PASS_CF_WORKER_SCRIPTS_READ` 모두 PASS. `wrangler-action@v4`에서 새 Worker 생성 및 `DISCORD_WEBHOOK_URL` 비공개 secret 1개, Durable Object binding `ALERT_STATE (AlarmState)`를 포함한 Worker 업로드 성공. Cron 트리거 **`17,47 * * * *` (UTC)** 정상 등록. 최종 버전 `0e29303a-f105-47e8-ae7d-6c40d084e55b`.
- 개발 PC에서 일회성 **읽기 전용** Wrangler 4.170.0 `deployments list --name cg-sp10-synthetic-cron-probe`는 원격 업로드 버전 `0e29303a-f105-47e8-ae7d-6c40d084e55b`가 100% 배포된 것으로 표시. `secret list --name`에는 `DISCORD_WEBHOOK_URL`의 `secret_text` **이름/유형만** 존재하며 값을 조회하지 않았다.
- 로그인된 Cloudflare Workers 대시보드는 대상 Worker **준비되었습니다**, 최신 버전 `0e29303a`, **공개 URL·라우트 0**, Cron 트리거 **1개**(`17,47 * * * *`), Durable Object `ALERT_STATE` 바인딩 **1개**로 독립 표시했다. 계정 화면에서 SP-10 신규 Worker와 기존 SP-04 Worker 2개, 무료 요청 한도 `0 / 100,000`이 관측됐다. 대상 Worker의 관측 시점 지난 24시간 호출 0·CPU 0ms·오류 0. **아직 예약 실발화는 아니다**.
- 로컬 읽기 전용 HTTPS 조회는 동일 `CodyGallery-SP10-Health/1.0` 헤더로 2초 간격 두 번 모두 HTTP 200·235 bytes·고정 SHA-256 `1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd` 일치. Worker 자체의 원격 실행 증거가 아닌 대상 원본 상태 확인이다.
- Windows `Get-ScheduledTask -TaskName 'Codygallery-SP10-*'` 결과 없음. 기존 Pages·Neon·AWS·SP-04 Worker 수정, 카드 등록·구독·유료 전환 수행하지 않았다.

## 미완료 게이트

- **NOT_OBSERVED:** 실제 Cloudflare Cron 자연 발화 최소 두 회. 조회 시점에는 Worker 호출/CPU 모두 0으로 실제 실행을 확인할 수 없었다.
- **NOT_RUN:** 자연 발화 이후 Worker/DO CPU·오류/사용량, SQLite DO 상태의 실행 간 지속, 실제 합성 장애→복구 Discord ACK·중복 억제, 불확정 발송(`pending`) 수동 복구. 최초 `healthy` 관측은 설계상 **Discord 0건이 정상**이며 무알림만으로 정상 동작을 확정하지 않는다.
- **UNRESOLVED:** 무료 한도 지속 여부와 실제 사용량, 장기 예약 누락 여부, Cloudflare 특정 실행 실패 원인. 일일 사용량 한도가 보인다고 CPU/DO 비용이 이미 검증된 것은 아니다.
- **최종:** 승인형 배포·원격 Worker/트리거/DO **바인딩** `PASS_REMOTE_DEPLOY_ONLY`; SP-10 전체 `IN_PROGRESS`, D-012 **PROPOSED**, 운영용 감시 채택 `NOT_APPROVED`. 이전 GitHub 자체 `schedule` 미관측과 Pages 전용 토큰 첫 배포 실패는 역사적 증거로 유지한다.
