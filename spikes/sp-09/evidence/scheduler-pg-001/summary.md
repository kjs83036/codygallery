# scheduler-pg-001 — Windows 예약 작업에서 실제 합성 PostgreSQL 백업·복원

- 2026-11-30 KST, G-002/T-003 및 G-003/T-005. [원시 결과 001](result.json) 및 [실행 인수 정비 후 002](../scheduler-pg-002/result.json): **각 26/26 PASS**. [일회용 예약 검증기](../../verify_pg_scheduler.ps1)가 Windows Task Scheduler에 현재 계정의 테스트 작업을 등록해 수동 시작하고 [기존 PostgreSQL 복원 실행기](../../run_backup_restore.py)를 호출했다. 작업 종료 코드 0, 실제 **PostgreSQL 17 pg_dump -Fc → 다른 일회용 PG17 컨테이너에 pg_restore → 안전 기록 재적용 26/26 PASS**를 확인했다.
- 합성 작품 5개·이미지 5개를 사용했고, 이전 백업으로 복원하더라도 최신 숨김·삭제·계정 삭제·URL 차단 기록이 반영되기 전 공개 후보 생성을 중단했다. 원시 결과의 actual_postgres_dump_restore, pg_docker_cleanup, task_removed, scratch_removed는 모두 true. 기존 Docker 자원, 실제 DB·학생 데이터·AWS·Cloudflare는 변경하지 않았다.
- [일별 합성 백업 관리기](../../daily_automation.py)의 monitor는 이전에는 날짜별 디렉터리 존재만 보고 건강 상태를 판단했다. 현재는 최근 7일 보유본의 manifest·덤프·이미지 SHA 및 합성 기준 시점을 확인하고, 손상 시 BACKUP_INTEGRITY_FAILED와 health=FAIL, 누락 시 health=WARNING을 보고한다. 새 백업 직후에도 과거 7일 보유본에 손상이 있으면 성공으로 반환하지 않고 만료 삭제를 중단한다.
- [Python 단위 회귀](../../tests/test_daily_automation.py)를 포함한 전체 SP-09 최종 검사는 **49 PASS / 1 SKIP**. SKIP 1개는 Windows의 심볼릭 링크 생성 권한이 없어 수행하지 못한 파일 링크 공격 모형이다. 해당 미실행을 PASS에 포함하지 않았다. 기존 [로컬 Docker 읽기 전용 저장소 마운트](../boundary-local-003/summary.md) PASS와 구분한다.
- Windows 임시 저장소의 원자적 디렉터리 게시에서 드물게 PermissionError/WinError 5가 발생하는 문제를 직접 재현했다(120회 재현 중 1회). [원자 게시 구현](../../boundary_contract.py)에 Windows의 해당 일시 잠금 오류 5/32에 한정한 유한 4회 재시도를 추가하고, 반복 실패는 안전하게 중단하도록 [회귀 테스트](../../tests/test_boundary_contract.py) 2건을 추가했다. 이후 동일 합성 백업 게시 반복 **180/180 PASS**. 일반적인 ACL 거부·독립 오프호스트 스토리지 장애 해결 증거는 아니다.

## 판정과 잔여

- **09-B/C/F의 일회성 Windows 스케줄러 호출 + 실제 합성 PG 복원은 부분 PASS.** persistent_daily_schedule=false이고 외부 알림·자동 월간 복원은 수행하지 않았다. 스케줄러의 지정 시각 자연 트리거, 장기 자동 반복, 7일 실제 시간 경과 역시 NOT_RUN이다.
- 이전 [원격 백업 후보](../../run_remote_backup.py)는 도구 안전 검사에서 **BLOCKED_TOOL_SAFETY**이며 이번 실행에서 호출하지 않았다. 실제 다른 물리 호스트·독립 저장소의 백업/복원, 영구 HMAC 키/신뢰된 최신 sequence, 운영 이미지/CDN 연결, 안전한 P1 공개 게이트는 미완료다.
