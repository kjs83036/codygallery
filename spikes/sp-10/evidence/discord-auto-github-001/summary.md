# SP-10 합성 Pages GitHub 예약 자동 알림 후보 — 원격 정상 점검·캐시 복원

- 검증 일시: 2026-12-01 21:45~21:46 KST.
- HEAD: main 4965eb618023b2d1c7a5e4bcef4080cd49fc3a73, [구현 PR #38](https://github.com/kjs83036/codygallery/pull/38) MERGED. 보호 main 필수 CI [#46649026873](https://github.com/kjs83036/codygallery/actions/runs/46649026873) 두 작업 SUCCESS.
- 실행 방식: 신규 워크플로의 **수동 workflow_dispatch 두 번**. 예약 schedule 이벤트는 **NOT_OBSERVED**다.
- [실행 1 #46649310692](https://github.com/kjs83036/codygallery/actions/runs/46649310692), status completed/success, 실행 파일: sp10-discord-auto-46649310692-1/result.json.
- [실행 2 #46649396856](https://github.com/kjs83036/codygallery/actions/runs/46649396856), status completed/success, 실행 파일: sp10-discord-auto-46649396856-1/result.json.

## 원격 실측 결과

| 결과 | 실행 1 | 실행 2 |
| --- | --- | --- |
| 합성 Pages HTTPS 검사 | 200/정상 2회 | 200/정상 2회 |
| `status` | PASS | PASS |
| `transition` | healthy | healthy |
| `discord_delivery` | NOT_SENT | NOT_SENT |
| GitHub Actions cache | 새 SQLite 생성·저장 | 실행 1 cache 복원·실행 2 cache 저장 |
| 실제 운영 제품 OFF | NOT_RUN | NOT_RUN |

수동 두 실행의 공개 아티팩트를 실제 다운로드해 HTTP 200 4회, 정상 판정, 알림 미발송을 확인했다. 원격 로그에서 **실행 2 캐시 복원 키 sp10-discord-auto-state-v1-46649310692-1**과 **실행 2 캐시 저장 키 sp10-discord-auto-state-v1-46649396856-1**을 확인했다. 백업 경로는 GitHub Actions 캐시이며 SQLite 내부에 웹훅 Secret이나 원격 응답 본문은 없다. 연결 방식은 repository 공개·표준 Ubuntu Runner이며 Cloudflare/AWS 자원 변경·유료 구독 활성화 없음.

## 사용자가 확인한 이전 웹훅 수신

이전 [실제 Discord 송신 #46643121873](../discord-live-002/summary.md)의 가상 장애·복구 두 건에 대해 **2026-12-01 사용자가 Discord 채널에 실제 두 메시지가 보인다고 확인**했다(USER_CONFIRMED_2/2). 본 문서의 자동 감시 수동 정상 점검 두 번에서는 알림이 필요하지 않아 추가 송신 **0건**이었다. 이전 채널 수신과 현재 자동 감시 기능의 실제 장애 시 발송 성공을 혼동하지 않는다.

## 남은 검증과 한계

- **NOT_OBSERVED:** 신규 GitHub schedule 이벤트의 실제 예약 실행. GitHub 예약은 지연·누락될 수 있으며 상시 감시 SLA가 없다.
- **NOT_RUN:** 합성 원격 Pages 진짜 장애 후 Discord 자동 경보/복구 전송, GitHub 간 장기간 state cache의 보존, cache 축출/실패 복원, 실제 제품 앱 전체 OFF 및 재개.
- **로컬 PASS:** 두 번 일치 실패/일치 정상/불일치, Discord 실패·429 백오프·전달 ACK·복구 재시도, 별도 실행의 SQLite 중복 억제 등 SP-10 231 PASS.
- **구조적 제약:** Actions cache는 축출 가능하고 alert API POST와 cache save가 단일 원자 트랜잭션이 아니므로 중복 없는 정확히 한 번 발송과 영구 오프호스트 원장을 보장하지 않는다.
- **무과금 조건:** 신규 결제 수단/구독/유료 리소스 생성 없음. GitHub 공개 저장소의 표준 Runner와 작은 Actions cache 범위만 사용. Cloudflare R2는 활성화하지 않았다.

판정: **자동 감시 원격 정상 경로 및 실행 간 캐시 복원 PASS**, 실제 장애→Discord 자동 알림은 **NOT_RUN**, SP-10 10-D **IN_PROGRESS**.
