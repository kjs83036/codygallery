# SP-10 Windows 예약 백업 트리거의 실제 자동 발화 (2026-12-02 KST)

- [PR #48](https://github.com/kjs83036/codygallery/pull/48) `main` 병합. 기존 GitHub Secret `DISCORD_WEBHOOK_URL`은 Windows에 복사하지 않고, 기존 저장소 무료 공개 GitHub Actions `sp10-discord-monitor-auto.yml`을 현재 PC의 `gh` 키링으로 호출하는 [등록 스크립트](../../register_host_discord_dispatch.ps1)·[실행기](../../run_host_discord_dispatch.ps1) 구현. 로컬 기록은 저장소 밖 `LOCALAPPDATA/Codygallery/SP10/dispatch`에 비밀값 제외 JSON으로 보존.
- 등록한 Windows 예약 작업 이름 `Codygallery-SP10-GitHub-Discord-Dispatch`, 반복 30분. 명시적 `Start-ScheduledTask` 후 `LastTaskResult=0`; 이때 시작한 [GitHub #46674790073](https://github.com/kjs83036/codygallery/actions/runs/46674790073)은 completed/success, [다운로드 원시 JSON](result.json)에서 이전 SQLite 상태 검사 `true`, HTTPS 200/200, `transition=healthy`, Discord `NOT_SENT` 확인.
- **실제 예약 자동 발화** 2026-12-02 **00:05:05 KST**, `LastTaskResult=0`, `NumberOfMissedRuns=0`, `NextRunTime=00:35:35 KST`. 자동 생성된 [GitHub #46674937225](https://github.com/kjs83036/codygallery/actions/runs/46674937225) completed/success; [원시 JSON](automatic/result.json)에서 이전 캐시 검증 `true`, HTTPS 200/200, 무발송 확인. 로컬 JSON 기록은 두 실행 각각 `DISPATCH_ACCEPTED`, `github_exit_code=0`과 정확한 공개 URL로 기록되어 있다.
- PowerShell 두 스크립트 parser PASS, `-DryRun` JSON 기록 PASS, 작업 스케줄러 실제 실행 두 번 및 원격 GitHub 성공 PASS. 작업은 사용자 Windows PC 전원·세션/키링·네트워크에 의존하고 GitHub에 도착한 이벤트는 **`workflow_dispatch`**다. **GitHub 자체 `schedule` 이벤트 여전히 NOT_OBSERVED**, 실제 제품 장애/클라우드 전체 OFF·자동 Discord 장애 경보/복구는 NOT_RUN. API/채널 ACK 0건이 정상 시험 결과다.
- D-002 과금 요소 0 조건 유지: 별도 결제 수단·구독·유료 자원 생성 없음. 기존 읽기 전용 Windows 작업도 보존.

판정: **Windows 30분 예약→GitHub 감시 실행 실제 자동 발화 PASS / GitHub 자체 schedule·제품 전체 장애 미실증 / SP-10 IN_PROGRESS**.
