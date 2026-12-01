# SP-09 — 백업·복구와 삭제 재노출 방지

- 기준: [09-A~F 기술 검증](../../docs/TECHNICAL_VALIDATION.md) 및 [P0 실행계획](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** [실제 합성 PG17 대용량 청크 스트리밍 백업·복원](evidence/stream-pg-001/summary.md) **2회 각 13/13**, [복구키 재래핑 합성 PG17 복원](evidence/sealed-key-004/summary.md) **19/19**, [로컬 Docker 역할별 키 문서 격리](evidence/key-scope-001/summary.md) **8/8**, [AES-256-GCM 합성 묶음 복원](evidence/sealed-local-001/summary.md) **14/14**, [서명 checkpoint 복원 004](evidence/local-recovery-004/summary.md) **29/29**, [경합·저장소 장애 003](evidence/boundary-local-003/summary.md) **29/29** 및 Windows 일회용 예약 PG 복원 **29/29 부분 PASS**. 실제 오프호스트 전송/복원은 **BLOCKED_TOOL_SAFETY**, 운영 키/독립 저장소·지속 자동화·실서비스 DB/이미지 전체 통합은 NOT_RUN.
- 소유한 임시 Docker 내부망과 **이름 지정 PG 볼륨 2개, 합성 데이터만** 사용한다. 원본 Neon, AWS, 학생 데이터와 기존 실행 중인 컨테이너·볼륨을 변경하지 않는다.
- 실험용 복구 모델: [안전 manifest·이미지 SHA 결속·서명된 최신 상태 검증](safety_manifest.py), [분리 서명 원장·checkpoint](trusted_checkpoint.py), [소형 AES-256-GCM 합성 묶음](sealed_backup.py), [제한 메모리 청크 AES-256-GCM 스트림](stream_backup.py), [실제 합성 PG stdout/stdin 스트리밍 실행기](run_stream_pg.py), [DEK/KEK 복구·교체 계약](key_recovery.py), [로컬 Docker 역할별 접근 검증기](run_scoped_mounts.py), [암호화·복구키 연계 합성 PG 실행기](run_sealed_restore.py), [암호화 의존성](requirements-crypto.txt), [일회용 PG 복원 실행기](run_backup_restore.py), [경계 실행기](run_boundary_cases.py), [로컬 원자적 저장소·보관 계약](boundary_contract.py), [일별 자동화·손상 감시](daily_automation.py), [Windows 예약 실험](verify_windows_scheduler.ps1), [Windows 합성 PG 예약 복원](verify_pg_scheduler.ps1), [원격 백업 후보(BLOCKED)](run_remote_backup.py), [복구 런북](RECOVERY_RUNBOOK.md), [실측 결과](RESULT.md).
- [신뢰 하한 별도 실패 도메인 실험](evidence/trust-domain-001/summary.md): 일회용 파일로 하한과 HMAC 원장/체크포인트 복구 **8 PASS**, 하한까지 동시에 과거 복사본으로 되돌릴 경우 재생 공격 가능성 **1 GAP_CONFIRMED**. 영구 독립 저장소를 갖추기 전 운영 복구 공개 금지.
- [외부 단조 floor API 계약 시뮬레이션](evidence/monotonic-floor-002/summary.md): 단일 PC 메모리 CAS와 HMAC 원장의 게시 순서·실패/복구 **9/9 PASS**, 동시 writer 8개 중 승자 1개. 실제 독립 영구 저장소가 아니므로 앞선 공동 rollback 위험 **GAP_CONFIRMED 유지**.

## 범위

1. 합성 작품 5건과 이미지 5개에 대해 PostgreSQL pg_dump -Fc 백업, manifest에 DB·행·이미지 체크섬 기록. 백업은 PG 볼륨 밖의 임시 공간에 두되, **실제 별도 서버나 클라우드 객체 저장소는 아직 아니다**.
2. 백업 이후 작품 숨김, 작품 삭제, 소유자 삭제, URL 차단을 변경하고 안전 기록을 **백업과 분리된 위치**에 저장. 실험 중에만 존재하는 무작위 HMAC 키와 신뢰된 최신 sequence를 사용한다.
3. 다른 신규 PG 컨테이너의 빈 DB에 이전 백업 복원. **최신 안전 기록 적용 전의 공개 거부**, 서명과 최신 sequence 검증 후 안전 변경을 DB에 재적용하여 공개용 1개 작품·1개 이미지로 제한하고 세대를 증가시킨다.
4. DB 백업·이미지 checksum 오류, manifest 위조 구조, 최신 안전 기록 누락·손상·지연, 보관 일자 누락을 검출. 7일 보관은 **가상 날짜와 데이터로만** 확인한다. 임시 백업 파일과 생성한 Docker 네트워크/볼륨/컨테이너는 정리한다.
5. 후속 경계 시험은 실제 PG exported snapshot 중 별도 세션의 DB 변경을 커밋하고 라이브 이미지와 불변 이미지 버전을 비교한다. 저장소/쓰기 장애를 모의하고 로컬 읽기 전용 mount를 시험하며 복원 DB에서 가상 시계 기간 정리를 수행한다.

## 재실행 기준

개발 PC에서 이미 사용 중인 Python 가상환경과 Docker Desktop의 로컬 postgres:17-alpine 이미지를 이용한다. 새로운, 아직 존재하지 않는 결과 경로를 인수로 주어 `run_backup_restore.py --output ...` 또는 `run_boundary_cases.py --output ...`을 실행한다. 기록을 덮어쓰지 않으며 결과 상태가 FAIL이면 공개 게이트를 통과하지 않는다.

이 실험기는 백업 저장소·안전 기록의 운영 권한/키 관리·실제 장기 보관 정책을 구현하지 않는다. 완전한 제품 백업이나 외부 서비스 공개에 사용해서는 안 된다.
