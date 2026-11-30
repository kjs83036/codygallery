# SP-10 외부 감지·합성 알림 원장 003

- 실행일: 2026-11-30 KST
- 대상: SP-10 전용 `codygallery-sp10-20261130a.pages.dev`와 같은 프로젝트의 존재하지 않는 8자리 deployment alias만 사용했다. 기존 서비스·배포 설정은 변경하지 않았다.
- 구현: [ops_monitor.py](../../ops_monitor.py)는 SP-10 전용 Pages host만 허용하고 redirect를 성공으로 따라가지 않는다. 정상 판정은 HTTPS 200과 기대 SHA-256 바이트가 동시에 일치해야 한다.
- 합성 알림 원장은 `publish_failed`, `report_created`, `free_limit_near`, `backend_down` 네 사건을 허용한다. 첫 사건 알림, 1시간 중복 억제 후보, 실패 delivery 60초 backoff/retry, resolve 후 재발 알림을 검증한다. 값은 P0 합성 후보이며 운영 정책 확정값이 아니다.

## 결과

- [최종 원시 결과](result.json): **13/13 PASS**.
- 정상 외부 경로: canonical `/` HTTP **200**, 배포 후보 `index.html`의 기대 SHA-256과 실제 응답 바이트 일치.
- 실패 외부 경로: 존재하지 않는 `deadbeef.<전용 프로젝트>.pages.dev/` HTTP **404**, `backend_down` 감지 후보로 정상 분류.
- 네 사건 모두 첫 관찰은 notify, 성공 delivery 뒤 반복은 deduplicate. `backend_down` delivery 실패 직후 59초에는 retry 억제, 60초 경계에서 retry 허용, resolve 뒤 새 장애는 다시 notify.

## 실패 기록과 제한

- [001 원시 실패](../ops-monitor-001/result.json)는 **11/13 PASS, 2 FAIL**로 보존한다. Cloudflare Pages가 `/index.html`을 `/`로 308 정규화하고 확장자 없는 미등록 경로를 SPA fallback으로 `index.html` 200 반환해 초기 가정이 틀렸다. 공급자 동작에 맞춰 canonical `/`과 존재하지 않는 deployment alias를 사용해 003에서 재검증했다.
- 003의 404 대조는 **외부 감지 경로가 unavailable deployment를 구분할 수 있음**을 보여주지만 실제 동작 중인 전체 앱을 종료한 실험은 아니다. `actual_full_app_shutdown=false`.
- 실제 Discord webhook/app 전달은 수행하지 않았다. delivery success/failure는 합성 입력이며 `actual_discord_delivery=false`다. 테스트 Discord 앱/비밀이 준비되기 전 실제 알림 전달·수신·중복은 **NOT_RUN**이다.
- 원장은 프로세스 메모리에만 존재하므로 운영 durable event store/스케줄러/다중 실행기 중복 제어를 대신하지 않는다.
