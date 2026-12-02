# SP-10 개발 PC 운영 의존성 철거·재발 차단 (2026-12-02 KST)

## 이유와 경계

- 사용자 확정: 현재 Windows 개발 PC는 미래 코디갤러리 운영 서버로 사용하지 않는다. 별도 보유 장비로의 이전 준비(T-005)는 개발 PC의 실험과 구분한다. [D-011](../../../../docs/DECISIONS.md).
- 기존 SP-10의 `Codygallery-SP10-ReadOnly-Monitor`, `Codygallery-SP10-GitHub-Discord-Dispatch`는 각 30분 반복 Windows 작업으로 실제 등록되어 있었고, 2026-12-02 09:06 KST 읽기 조회에서 둘 다 `Ready` 상태였다.
- 역사적 Windows 자동 예약·GitHub 수동 이벤트 `workflow_dispatch`의 PASS는 [ops-host-scheduled-006](../ops-host-scheduled-006/summary.md), [host-dispatch-001](../host-dispatch-001/summary.md) 및 [host-dispatch-002](../host-dispatch-002/summary.md)에 보존한다. 이 성공은 개발 PC가 운영 감시 서버로 적합하다는 의미가 아니다.

## 실제 실행

1. 현재 사용자 Windows 작업 스케줄러에서 정확히 위 두 이름을 `Unregister-ScheduledTask -Confirm:$false`로 각각 등록 해제. 양쪽 모두 `REMOVED` 반환.
2. 각 이름으로 `Get-ScheduledTask`를 재조회하여 두 작업 모두 **`VERIFIED_ABSENT`**. 다른 Windows 예약 작업은 건드리지 않았다.
3. 기존 `register_host_monitor.ps1`, `register_host_discord_dispatch.ps1`은 기록 및 잔여 작업 정리를 위해 파일을 유지하되 **`-Remove`만 허용하도록 변경**. 운영 예약 설치 경로는 삭제했다. 로컬 합성 실행기와 과거 테스트·증거는 보존.
4. 저장소 [AGENTS.md](../../../../AGENTS.md), [P0 검증 계약](../../../../docs/P0_EXECUTION_PLAN.md), [이전 계획](../../../../docs/AWS_TO_LOCAL_PLAN.md), [목표 지도](../../../../docs/PROJECT_MAP.md), [인계](../../../../docs/NEXT_SESSION.md)에 개발 PC 비운영 경계를 명시했다.
5. [CI 자동 회귀](../../tests/test_development_host_boundary.py)는 Windows PowerShell 예약 등록을 저장소 전체에서 스캔하고, 실행 후 정리되는 SP-09 일회용 리허설 2개만 허용한다. 기존 반복 등록을 포함한 최초 검사는 **3 FAIL/1 PASS**로 재현했고 설치 경로 제거 후 **4 PASS**로 전환했다.

## 판정

- 운영 예약 두 작업 제거 **PASS**. 해당 작업을 다시 설치할 수 있는 코드 경로 차단 **PASS**(정적 계약). 다른 모든 운영 의존성의 자동 탐지·외부 환경 차단을 의미하지 않는다.
- GitHub 자체 `schedule` 발화 **NOT_OBSERVED**, 실제 제품 장애/복구의 외부 자동 Discord 알림·독립 영구 상태 **NOT_RUN**. SP-10 전체 **IN_PROGRESS**.
- 비용·클라우드 계정·배포·운영 데이터·실험 원시 증거 변경 없음. 정식 운영 배치 결정 전까지 개발 PC 상시 우회 실행 금지.
