# SP-09 SQLite 영속 단조 floor의 독립 프로세스 CAS (2026-12-01~02 KST)

- [PR #45](https://github.com/kjs83036/codygallery/pull/45) `main` 병합. [SQLite adapter](../../sqlite_floor.py)를 원장·체크포인트와 **서로 분리된 제한 권한 폴더**에서 명시적으로 bootstrap하고, 이후에는 기존 DB만 열어 SQLite `BEGIN IMMEDIATE`·`synchronous=FULL` 및 매 요청 새로운 연결·`integrity_check`와 연결 SHA-256 이력 검사로 단조 floor를 조회/원자 CAS한다.
- [회귀](../../tests/test_sqlite_floor.py): **6개 독립 Python writer 중 1명 CAS 성공·5명 충돌**, 재시작 후 파일 영속 보존, 변경·누락 DB/잘못된 ACL 차단, Windows DACL 실제 검사, DB만 과거로 바뀌면 체크포인트 불일치 거부. 신규 회귀 **12 PASS·1 SKIP(POSIX 전용)·8 subtests**, SP-09 전체 이전 추가 검증에서 **157 PASS·2 SKIP·8 subtests** 보고.
- **기존 위험 유지:** 원장·체크포인트·floor DB를 같은 권한/백업 도메인에서 통째로 과거로 되돌리면 old 104/103이 다시 검증되는 **`GAP_CONFIRMED`를 실제 파일 복사/복구로 재현**했다. SQLite 디스크 영속성은 독립 실패 도메인·오프호스트 불변 anchor, 실제 운영 영구 키 보관/다중 호스트 CAS의 대체물이 아니다. 해당 원격 실증은 NOT_RUN, 과거 원격 전송 `BLOCKED_TOOL_SAFETY` 유지.

판정: **실제 같은 PC 파일 영속·프로세스 원자성 PASS / 공동 rollback GAP_CONFIRMED / SP-09 IN_PROGRESS**.
