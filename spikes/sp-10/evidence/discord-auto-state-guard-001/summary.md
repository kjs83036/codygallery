# SP-10 캐시 유실 차단과 원격 상태 복원 (2026-12-01~02 KST)

- [PR #44](https://github.com/kjs83036/codygallery/pull/44) 병합 `753f86e4d025a4099898e680dc2da7469f11cc8d`; `.github/workflows/sp10-discord-monitor-auto.yml`에 `--require-prior-state`를 추가했다. 캐시 부재·손상·필수 테이블 누락 시 새 정상 SQLite를 만들지 않고 **HTTP 검사와 Discord POST 이전에 차단**한다.
- [GitHub 실제 수동 실행 #46671118809](https://github.com/kjs83036/codygallery/actions/runs/46671118809) completed/success. 내려받은 [원시 JSON](result.json): `status=PASS`, `transition=healthy`, `prior_state_required=true`, `prior_state_validated=true`, 두 HTTPS 200·정확 SHA, `discord_delivery=NOT_SENT`. 원격 이전 캐시 키 `sp10-discord-auto-state-v1-46649396856-1` 복원 후 신규 캐시 키 `sp10-discord-auto-state-v1-46671118809-1` 저장을 확인했다.
- 로컬 관련 pytest **17 PASS**, 원장 유실/손상 fail-closed 및 유지된 원장의 실제 장애→복구 상태 전환 검증. 이 실험은 실제 장애나 GitHub `schedule`이 아니라 **`workflow_dispatch` 정상 경로**다. GitHub cache 축출 시 **감시는 중단**하므로 대체 원장/복구 작업은 미완료다. 정확히 한 번 Discord 전송 및 오프호스트 영구 원장도 보장하지 않는다.

판정: **기존 캐시 복원·유실 차단 PASS / 예약 `schedule` NOT_OBSERVED / SP-10 IN_PROGRESS**.
