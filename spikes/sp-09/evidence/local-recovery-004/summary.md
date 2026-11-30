# local-recovery-004 — 분리 서명 원장·신뢰 checkpoint 사용한 합성 PostgreSQL 복원

- 2026-11-30 KST, G-002/T-003·G-003/T-005. [실제 PostgreSQL17 복원 원시 결과](result.json) **29/29 PASS**. 일회용 Docker 내부망의 소스 PG17에 합성 작품 5개·이미지 5개를 작성하고 4,123바이트 custom-format 덤프를 생성, 다른 신규 PG17 컨테이너에 복원한 뒤 최신 안전 기록 재적용 및 공개 후보를 검사했다. 기존 003의 26/26에 원장·checkpoint 검증 3개를 추가했으며 이전 증거는 보존했다.
- [분리 서명 원장 계약](../../trusted_checkpoint.py): 백업 폴더와 다른 임시 디렉터리의 HMAC 서명 기록을 연속 파일로 저장하고, 또 다른 임시 디렉터리의 서명된 checkpoint가 최신 순서·파일 해시·최종 공개 세대를 가리키도록 검증한다. 복원 호출자는 별도로 신뢰하는 최소 safety sequence와 최소 공개 세대를 주어야 한다. 키는 매 실험 생성돼 종료 시 폐기되며 코드·Git 증거에 기록되지 않는다. checksum만 있는 백업으로 최신 삭제 상태를 판단하지 않는다.
- [64 PASS/1 SKIP 단위 회귀](../../tests/test_trusted_checkpoint.py): 과거 checkpoint의 최신 상태 rollback, 연속 기록 누락·추가·내용 변경, 다른 키, 미완료 게시 파일, 불연속 sequence·세대 역행·중복 안전 이벤트의 fail-close를 검사했다. 별도 Python 프로세스에서도 동일 디스크에 남은 기록을 키 표준입력으로 재검증했다. SKIP 1개는 기존 Windows symlink 생성 권한 미확보 건이고 이번 신규 체크포인트 검사 자체는 통과했다.
- [실제 PG17 결과](result.json): source/restore 호스트 포트 미노출·전용 internal 네트워크, 체크포인트 서명 및 high-water floor 검증, stale checkpoint 거부, 과거 복원 후 삭제/차단 재적용, 공개 후보 **작품 1개·이미지 1개, 세대 105(안전 sequence 104)**, backup_seconds=0.563·restore_seconds=1.141. 각 로컬 임시 Docker 컨테이너·네트워크·볼륨 정리 **cleanup_confirmed=true**.

## 엄격한 미충족 조건

- 두 원장/체크포인트 디렉터리는 **모두 같은 개발 PC의 일회용 폴더**이며, 물리·권한상 독립/쓰기 금지/불변 스토리지가 아니다. 양쪽을 과거 버전으로 함께 교체하고 호출자의 trusted floor도 내려갈 경우 **rollback을 막는다고 주장할 수 없다**. 최신 floor는 현재 합성 실행기의 상수이며 운영에서 인증된 독립 보관·동기화·감사를 검증하지 않았다.
- HMAC은 **무결성·출처 검증이지 데이터 암호화가 아니다**. AES-GCM 등 검증된 암호화 구현/키 보존·회전·권한 분리·도난 대응, 실제 오프호스트 백업, 복수 장애 도메인·월간 복원, 실제 7일 경과는 **NOT_RUN**. 기존 원격 전송은 **BLOCKED_TOOL_SAFETY**를 유지한다. 운영 전환 승인/실제 게시 허용이 아니다.
