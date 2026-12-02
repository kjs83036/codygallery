# SP-10 개발 PC와 독립된 GitHub 예약 감시 재등록 검증 (2026-12-02 KST)

## 실제 현상과 읽기 전용 확인

- 사용자 결정 [D-011](../../../../docs/DECISIONS.md): 개발 PC 운영 감시/상시 예약 금지. 2026-12-02 09:22 KST Windows `Codygallery-*` 상시 예약 작업 없음.
- GitHub 저장소 `kjs83036/codygallery`는 **public, fork 아님, archived 아님, default branch `main`**, GitHub Actions `enabled=true`. 해당 두 워크플로 REST API 상태는 모두 `active`. 같은 저장소 `actions/runs?event=schedule`의 `total_count=0` (2026-12-02 09:22 KST). GitHub의 이벤트 미생성 원인은 확정할 수 없다.
- GitHub 공식 문서상 `schedule`은 기본 브랜치에서만 실행되고 높은 부하 때 지연·누락 가능하며 cron 변경은 비활성 예약의 재활성화 수단이다: [이벤트 규격](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows), [문제 해결](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows). 현재 API `active`여서 비활성 상태가 원인이라는 증거는 없다.

## 변경한 후보와 실제 독립 실행 증거

- 외부 읽기 전용 GitHub Ubuntu 감시: 매시 `7,37`에서 `27,57`(UTC)로 수정. Discord GitHub Ubuntu 감시: `13,43`에서 `29,59`(UTC)로 수정. 모두 **30분 주기 유지**, 개발 PC·Windows 예약·새 자격증명·유료 제공자·배포 변경 없음. 실행의 실패도 정상 이벤트를 위장하지 않는다.
- 변경 전 원격 **수동 GitHub 호출** [#46778499956](https://github.com/kjs83036/codygallery/actions/runs/46778499956) `workflow_dispatch` success. [원시 결과](manual-readonly/sp10-external-monitor-readonly-46778499956-1/result.json)는 `PASS`이고 SSH/개발 PC가 아닌 GitHub Ubuntu Runner에서 공개 합성 Pages를 조회했다.
- 변경 전 원격 **수동 Discord 감시** [#46778504524](https://github.com/kjs83036/codygallery/actions/runs/46778504524) `workflow_dispatch` success. [원시 결과](manual-discord/sp10-discord-auto-46778504524-1/result.json)는 `PASS`, `healthy`, 이전 SQLite 캐시 유효, `discord_delivery=NOT_SENT`, `actual_product_outage=NOT_RUN`. 건강 상태의 무발송이 정상이다.
- `spikes/sp-10/tests/test_external_runner_smoke.py`와 `test_discord_auto_monitor.py`는 새 예약식을 고정한다. 기존 서비스의 실제 OFF·복구/일괄 점검, GitHub `schedule` 발화는 수동 실행으로 대체할 수 없다.

## 판정

- 변경 전 GitHub Runner 독립 정상 경로 및 캐시 유효 검사: **PASS**.
- GitHub 예약 이벤트 실제 발화는 새 cron이 `main`에 병합된 뒤 `event=schedule` API 기록과 artifact로 별도 판정한다. 미관측이면 **NOT_OBSERVED**, 단순 cron 변경만으로 고쳤다고 판정하지 않는다.
- GitHub Actions 캐시 축출 시 감시 중단·실제 제품 전체 장애·독립 영구 알림 원장과 Discord 장애 자동 통보: **NOT_RUN/IN_PROGRESS**. D-002 무과금, D-011 개발 PC 배제 유지.
