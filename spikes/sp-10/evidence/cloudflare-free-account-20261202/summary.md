# SP-10 Cloudflare Workers Free 계정 실조회와 배포 경계 (2026-12-02 KST)

## 실제 로그인된 계정 UI 조회

- Cloudflare 대시보드의 **Workers 요금제**에서 무료 **US$0 / 현재 요금제** 확인. Paid US$5/월 + 사용량은 **업그레이드 버튼**으로 표시되어 미가입.
- 무료 Workers: 요청 **100,000/일**, 호출당 CPU **10ms**, Cron 트리거 **5개/계정**.
- SQLite Durable Objects Free: 요청 **100,000/일**, 기간 **13,000 GB-s/일**, SQL 행 읽기 **5,000,000/일**, SQL 행 쓰기 **100,000/일**, SQL 저장 **5GB**. 이 한도는 계정 전체에서 공유되며 실제 사용량·충분한 CPU 여부는 별도 실증 필요.
- Workers 및 Pages 목록에서 현재 Worker는 `cg-sp04-do-gate-1201` **1개**, 나머지 **5개는 Pages**. 기존 Worker 설정 > **Cron 트리거: 설정된 cron 트리거가 없습니다** 확인. 조회 시점의 확인 가능한 Cron 점유 **0/5**. 후보 1개를 추가하면 **1/5**로 무료 최대치 이내.
- 대시보드 오늘 요청은 **0/100,000**으로 표기. 기존 Worker 상세의 24시간 호출 **344**, CPU 표시 **854µs**는 기존 SP-04 Worker 수치이며 새 SP-10 감시 CPU 증거가 아님.
- 로그인된 계정의 Wrangler OAuth 읽기 `whoami` 성공. 현재 요금제 확인은 계정 콘솔을 통한 읽기이며 API 인증만으로 구독 상태를 추측한 것이 아님.

## GitHub 기존 Secret·환경 경계

- GitHub REST에서 저장소 secret 이름 `DISCORD_WEBHOOK_URL` 존재 확인. **값은 조회하거나 복사하지 않음**.
- 기존 환경 `sp10-pages-probe` secret 이름 `SP10_CLOUDFLARE_ACCOUNT_ID`, `SP10_CLOUDFLARE_API_TOKEN` 존재 확인. 환경 보호 규칙은 `required_reviewers`, `branch_policy`. 등록된 API 토큰이 Workers Script 쓰기 권한을 실제로 보유하는지는 아직 미검증.
- 공식 `cloudflare/wrangler-action@v4`는 `workingDirectory`, `secrets` 입력을 지원하고 Runner 내부의 비공개 환경변수에서 Cloudflare Worker Secret을 설정. [공식 사용법](https://github.com/cloudflare/wrangler-action#configuration). Secret 원문 공개·로컬 파일 저장 없이 승인된 CI Runner 경로만 사용.

## 검증·판정

- [신규 GitHub 승인형 배포 경로](../../../../.github/workflows/sp10-cron-free-deploy.yml)는 **수동 `workflow_dispatch` 전용**, 기존 `sp10-pages-probe` 환경 승인 후에만 실제 Worker 배포. `main` HEAD+성공 CI run 검증, 후보 Worker 이름·비공개 URL·Cron 1개·SQLite DO 계약 검사, GitHub Secret 환경 사용. 일반 필수 CI는 **배포하지 않음**.
- [계약 검사](../../tests/test_free_cron_deploy_policy.py): 기존 Worker 이름으로 덮어쓰기, 공개 URL, 임의 Cron·유료/기타 리소스 바인딩을 차단한다. Secret은 등록된 이름만 전달하며 값 자체를 공개 로그로 남기지 않는다.
- **확정:** 현재 계정 Workers Free, Cron 0/5, 재사용 가능한 기존 GitHub Secret과 승인 게이트 존재. **미확정:** GitHub에 등록된 Cloudflare API 토큰의 실제 Worker 쓰기 권한, 승인형 배포의 성공, CPU·정기 실발화·원격 DO 상태와 Discord 장애/복구 ACK. Free 정책은 확인했어도 사용량·성능 측정 전 운영 완료로 판정하지 않는다.
