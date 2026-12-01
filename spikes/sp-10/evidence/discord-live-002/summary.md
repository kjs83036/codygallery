# SP-10 Discord 실제 웹훅 테스트 — discord-live-002

- 시각: 2026-12-01 21:08 KST (`result.json`의 `checked_at_utc=2026-12-01T12:08:07+00:00`).
- 근거: [GitHub Actions #46643121873](https://github.com/kjs83036/codygallery/actions/runs/46643121873), `workflow_dispatch`, `completed/success`, `main` HEAD `0fdba99e28ce891cecc26bdace67477a6f08541b`; 아티팩트 `sp10-discord-smoke-46643121873-1/result.json` 7일 보관.
- 코드 병합: [PR #36](https://github.com/kjs83036/codygallery/pull/36) `MERGED`, 필수 CI [#46642855826](https://github.com/kjs83036/codygallery/actions/runs/46642855826) 두 작업 모두 `success`; 로컬 `spikes/sp-10/tests` **221 PASS**, `git diff --check` PASS.
- 안전 경계: GitHub Actions Secret `DISCORD_WEBHOOK_URL` **이름 등록만 확인**, 비밀 URL의 값·원격 응답 원문·Discord 메시지 ID는 로그/아티팩트/저장소에 보관하지 않았다. `main`에서만 수동 실행되며 `contents: read`, 배포·DB·Cloudflare/AWS 리소스 변경 없음. GitHub 공개 저장소의 표준 Ubuntu Runner를 사용한다. 실제 장애 유발 없음.

## 실측 결과

GitHub Actions 아티팩트 `result.json`을 실제 다운로드해 확인했다.

| 필드 | 결과 |
| --- | --- |
| `status` | `PASS` |
| `incident_acknowledged` | `true` |
| `incident_http_status` | `200` |
| `incident_reason` | `message_acknowledged` |
| `incident_deduplicated_after_reopen` | `true` |
| `incident_resolved_in_journal` | `true` |
| `recovery_acknowledged` | `true` |
| `recovery_http_status` | `200` |
| `recovery_reason` | `message_acknowledged` |
| `recovery_deduplicated_after_reopen` | `true` |
| `synthetic_incident_only` | `true` |

Discord 공식 HTTPS `wait=true`가 **HTTP 200 + 유효 메시지 ID**를 각각 반환했으므로 장애/복구 테스트 메시지 **2건의 서버 ACK PASS**다. 동일 GitHub 실행 내 SQLite 원장을 서로 다른 연결로 다시 연 다음 두 사건의 재송신 후보를 억제한 것은 **PASS**다. `@everyone`/역할 언급은 payload의 `allowed_mentions.parse=[]`로 금지했다.

## 미충족 범위

- 실제 Discord 사용자 채널 화면의 육안 확인: 서버 ACK 검증 당시에는 **NOT_RUN**이었으나, **2026-12-01 사용자가 가상 장애·복구 두 건이 채널에 표시됐다고 직접 확인**했다(USER_CONFIRMED_2/2). 화면 캡처나 독립 실행기 검증은 제공되지 않았으므로 서버 ACK 실측과 사용자의 화면 확인을 분리해 기록한다.
- 실제 클라우드 앱 전원/서비스 전체 OFF→감지→복구: **NOT_RUN**. 가상 사건은 실제 장애가 아니다.
- GitHub 서로 다른 워크플로 실행 간 영속 SQLite, 운영 예약 감시가 감지한 실제 장애의 Discord 자동 발송: **NOT_RUN**. 현재는 `workflow_dispatch` 수동 검사만 송신한다.
- 실제 Discord 429/5xx를 강제로 발생시킨 재시도: **NOT_RUN**. 모의 HTTP/SQLite 테스트로 계약만 검증했으며, 외부 rate limit 유발을 시도하지 않았다.
- Cloudflare R2 구독·결제 활성화: **NOT_RUN/금지**. D-002의 무과금 조건을 유지한다.

SP-10 10-D **부분 PASS**, 전체 SP-10 **IN_PROGRESS**. 기존 공급자 직접 배포 우회 기술적 `FAIL`과 사용자 `ACCEPTED_RISK` 및 `NOT_REQUIRED` 경계는 변경하지 않는다.
