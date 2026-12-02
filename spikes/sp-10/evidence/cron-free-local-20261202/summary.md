# SP-10 Cloudflare Workers Free Cron 합성 대안 001 — 로컬 구현·원격 배포 보류

2026-12-02 KST. 목표 G-002/T-003, SP-10 10-D, D-002/D-011/D-012.

- GitHub `schedule` 전체 원격 이력: 09:46 KST REST `total_count=0`, 지난 수동 `workflow_dispatch` 두 작업은 성공. 12월 2일 재등록 시도 후에도 예약 발화 실증 실패. Windows `Codygallery-*` 예약 작업 0개 유지.
- Cloudflare 공식 자료 검증: Workers Free Cron 최대 5개/계정, Free 작업당 10ms CPU, SQLite-backed Durable Object Free 한도 존재. 실제 계정 요금제 Free·현재 Cron 총량은 **계정 구독 읽기 증거 미확보**.
- 기존 Windows Wrangler OAuth 연결 읽기 조회 `whoami` **PASS**, 인증 비밀·토큰·webhook 출력/저장 없음. 새 유료 결제·구독·Cloudflare 작업 생성 없음.
- 새 후보: `spikes/sp-10/cron-worker`에 별도 30분 Cron Worker, 두 번의 고정 URL SHA 조회, 비공개 SQLite DO 상태, Discord 엄격 웹훅 및 ACK 선점 규약.
- Node 독립 테스트 **15/15 PASS**: 정확 바이트/HTTPS·리다이렉트·크기·네트워크 오류, 부정확 2회, 웹훅·ACK, 상태 전환·중복 억제, 미확정 ACK 영구 차단, 영속 원장 손상 시 발송 금지.
- Wrangler `4.170.0 deploy --dry-run`: 번들 6.90KiB, SQLite DO `ALERT_STATE` 바인딩 검증 **PASS**. 원격 실행·배포 **NOT_RUN**.
- 로컬 Wrangler `dev --test-scheduled --local`: `127.0.0.1:8789/__scheduled?cron=...` HTTP **200**, 일반 `/` HTTP **404**. 가짜 webhook은 로컬 테스트 인수로만 전달. 테스트 서버 종료, 포트 연결 불가·Windows 예약 작업 0개 **PASS**. 이 응답은 GitHub/Cloudflare 실제 예약 이벤트·Discord 알림·원격 상태 보존의 증거가 아니다.
- 보류: Cloudflare 계정 Workers Free 구독·유료 전환 차단 증거, 계정 Cron 점유 수·공유 무료 한도, 안전한 Discord Secret 등록, SQLite DO 실제 원격 보존, 실제 예약 발화/CPU·ACK·장애→복구. **BLOCKED_ACCOUNT_PLAN_AND_SECRET**, SP-10 **IN_PROGRESS**.
