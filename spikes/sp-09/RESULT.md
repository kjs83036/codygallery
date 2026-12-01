# SP-09 실험 결과 — IN_PROGRESS

## stream-pg-001/002 — 제한 메모리 청크 AES-GCM PG17 백업·복원 (2026-11-30 KST)

- [원시 실측 001](evidence/stream-pg-001/result.json) / [상세 요약](evidence/stream-pg-001/summary.md): 실제 일회용 PG17 소스의 pg_dump stdout을 [청크 AEAD](stream_backup.py)로 암호화하여 평문 파일 없이 백업하고 신규 PG17 pg_restore stdin으로 인증 복호화. **13/13 PASS**, 5,556,182바이트 덤프→5,556,950바이트 암호문(256KiB 청크 22개), 생성한 합성 payload 135,000행·4,320,000바이트 복원, 이미지 SHA 및 최신 삭제·차단 재적용 후 공개 후보 작품 1개/이미지 1개, 신규 컨테이너·볼륨·내부망 정리 PASS.
- [청크 암호화 단위 회귀](tests/test_stream_backup.py) **29/29 PASS**, SP-09 전체 **138 PASS / 1 SKIP**(기존 Windows symlink 권한). 48MiB+17바이트 합성 스트림을 전체 메모리 적재 없이 처리(측정 peak 20MiB 미만), 청크 변조/누락/순서 변경·파일 잘림·종료 인증 태그/헤더 신뢰값 불일치를 차단했다. 단, **종료 태그 확인 전 복호화 일부가 격리 staging 대상에 전달될 수 있다.** 완결·정합성·최신 안전 원장 확인 전 실제 공개 금지.
- [실제 합성 PG17 독립 재실행 002](evidence/stream-pg-002/result.json)도 **13/13 PASS**, 신규 난수 기반 덤프 5,556,310바이트·22청크, 안전 공개 후보 동일, 일회용 Docker 자원 정리 PASS.
- **미충족:** 이 실험은 동일 PC의 일회용 Docker·키 메모리/임시 폴더를 사용한다. 실제 오프호스트 저장소 ACL/불변성·영구 KEK·독립 장치 복구, 운영 DB/이미지 전체 원자 백업·복구 및 지속 자동화/RPO/RTO는 **NOT_RUN**. 이전 원격 전송은 **BLOCKED_TOOL_SAFETY** 유지.

## sealed-key-004 및 key-scope-002 — 복구키 재래핑·역할별 접근 분리 (2026-11-30 KST)

- [키 복구 후 실제 합성 PG17 복원 004](evidence/sealed-key-004/summary.md) / [원시 결과](evidence/sealed-key-004/result.json): DEK를 별도 KEK로 보호하고 새 KEK로 재래핑해 구 문서를 실험 공간에서 폐기한 뒤, **AES 암호문은 재암호화하지 않고** 신규 PostgreSQL17에 복원했다. **19/19 PASS**(이전 003도 18/18 PASS), 원본 공개 후보는 최신 안전 체크포인트 재적용 후 작품 1개·이미지 1개만 허용.
- [Docker 역할별 읽기 전용 접근 격리](evidence/key-scope-001/summary.md) / [재검증 원시 결과 002](evidence/key-scope-002/result.json): 백업과 래핑 DEK의 다른 폴더를 별도 비특권 컨테이너에 제공하고 상호 미노출, 허용된 복원 읽기, 마운트 쓰기 거부·SHA 불변·컨테이너 정리 **8/8 PASS**(001도 8/8). [키 복구·교체 단위 테스트](tests/test_key_recovery.py) **24/24 PASS**, 별도 Python 프로세스 키 복구 포함. 전체 SP-09 **109 PASS / 1 SKIP**(기존 Windows symlink 생성 권한).
- **중요한 한계:** 이 결과는 동일 PC의 임시 디렉터리·Docker 마운트 정책 및 실험 중 메모리의 KEK에 한정한다. **실제 오프호스트 저장소의 ACL/불변성, 영구 키 금고·재해 시 키 복구, 별도 물리 호스트 복원은 NOT_RUN**이며 이전 원격 전송은 **BLOCKED_TOOL_SAFETY**. SP-09 전체 **IN_PROGRESS**, 공개 보류.

## sealed-local-001 — AES-256-GCM 합성 백업·복원 (2026-11-30 KST)

- [원시 암호화 복원 결과](evidence/sealed-local-001/result.json) / [상세 검증](evidence/sealed-local-001/summary.md): 합성 PostgreSQL17 DB 덤프+이미지+manifest를 [AES-256-GCM으로 암호화](sealed_backup.py)하여 임시 백업 폴더에 **암호문만** 보관하고, 다른 신규 PG17에 복원한 다음 최신 서명 원장·체크포인트를 적용해 안전 후보 생성 **14/14 PASS**. 4,123바이트 덤프→9,935바이트 V1 암호화 묶음, 백업+암호화 0.266초/복호화+복원+안전 재적용 1.188초(합성 기준). 키 ID·nonce·메타데이터 AAD와 cryptography 50.0.2의 AEAD 적용.
- [AEAD 단위 회귀](tests/test_sealed_backup.py) **21/21 PASS**, 전체 SP-09 **85 PASS / 1 SKIP**(기존 Windows symlink 제한). 바뀐 암호문·nonce·metadata, 틀린 키, 이전 키 분실, 외부 manifest 해시 불일치를 fail-close 검증. 키는 메모리 임시 수명으로 실운영 키 복구/영구 암호화 저장소·대규모 스트리밍·일일 자동화/월간 복원 **NOT_RUN**. 기존 원격 전송 **BLOCKED_TOOL_SAFETY**, 공개 보류.
- [암호화 통합 재검증 002](evidence/sealed-local-002/result.json): 새 암호키·일회용 PG17 환경에서 **14/14 PASS**, 기존 001과 다른 암호문 SHA·동일 안전 후보(작품 1개·이미지 1개), 임시 Docker 자원 정리 확인.

## local-recovery-004 — 분리 서명 원장 및 체크포인트 (2026-11-30 KST)

- [원시 복원 결과 004](evidence/local-recovery-004/result.json) / [상세 요약](evidence/local-recovery-004/summary.md): 합성 PostgreSQL17 백업·신규 DB 복원·최신 안전 기록 검증 **29/29 PASS**, 임시 Docker 자원 정리 확인. [연속 서명 원장](trusted_checkpoint.py)과 별도 HMAC checkpoint를 이용해 정상 시계열·과거 복귀·누락·변조·다른 키·최소 안전 sequence/공개 세대 하한을 검증했다. SP-09 Python 단위 **64 PASS / 1 SKIP**(기존 Windows symlink 권한 제한); 별도 Python 프로세스에서 서명 checkpoint 재검증 PASS.
- [Windows 예약 재검증 003](evidence/scheduler-pg-003/result.json): checkpoint 통합으로 검증 수가 26→29로 증가한 예약 실행기를 갱신, **29/29 PASS**, Task Scheduler 종료 코드 0·임시 작업/디렉터리 및 Docker 자원 정리 PASS. 예약 작업은 일회용으로 실행 후 제거했으며 실제 지속 월간 복구 예약은 NOT_RUN.
- **운영 대비 한계:** 원장과 checkpoint는 같은 PC의 분리 폴더이고 비밀키는 실행마다 폐기, floor는 합성 실행기에서 제공한다. 영구 보호된 외부 신뢰 anchor·운영 키 백업/회전·실제 스토리지 ACL, **백업 데이터 암호화 및 독립 호스트 저장**은 **NOT_RUN**. 두 저장소와 외부 floor를 함께 롤백하면 막을 수 없는 모형이다. 이전 오프호스트 전송 요청은 **BLOCKED_TOOL_SAFETY** 유지. SP-09 전체 **IN_PROGRESS** 및 공개 보류.

## scheduler-pg-001/002 및 백업 건강 상태 회귀 (2026-11-30 KST)

- [실제 Windows 예약 작업 합성 PG17 실행](evidence/scheduler-pg-001/summary.md) / [최종 원시 결과 002](evidence/scheduler-pg-002/result.json): Windows 일회용 작업 **2회**에서 실제 pg_dump·별도 pg_restore·최신 안전 기록 재적용 **각 26/26 PASS**, 작업 결과 0, 임시 작업·Docker 리소스·결과 폴더 정리 확인.
- 기존 [일일 합성 감시](daily_automation.py)의 날짜별 폴더만 보는 상태 판단을 수정했다. 최근 7일 보유본의 manifest·이미지·DB 데이터를 검증하고, 손상 시 BACKUP_INTEGRITY_FAILED/health=FAIL, 누락 시 health=WARNING 및 모니터 CLI 종료 코드 3. 손상된 이전 백업이 남아 있으면 새 백업이 있어도 성공 판정과 오래된 백업 삭제를 중단한다. Windows 원자 게시 중 간헐 WinError 5 재현 후 제한 재시도·회귀 검증, 합성 게시 **180/180 PASS**. Python 최종 테스트 **49 PASS / 1 SKIP**(Windows symlink 생성 권한 제한).
- 운영 지속 스케줄·독립 외부 스토리지·실제 7일 경과·월별 반복·알림 전달은 **NOT_RUN**. 이전 원격 파일 전송의 **BLOCKED_TOOL_SAFETY** 유지. SP-09 전체 **IN_PROGRESS**, 서비스 공개 보류.

## scheduler-win-001/002 (2026-11-30 KST)

- [일회용 Windows Task Scheduler 실측](evidence/scheduler-win-001/summary.md) / [최종 원시 결과 002](evidence/scheduler-win-002/result.json): 001/002 모두 작업 등록·수동 시작·종료 코드 0, 합성 백업 파일 생성·누락 경고·임시 작업과 저장소 정리 **PASS**. 일별 합성 실행/기간·장애 회귀 및 원격 진입 경계 단위 테스트를 추가했다. **지속 운영 예약·외부 알림·실제 일주일 경과·제품 DB 백업은 NOT_RUN**.
- 실제 기존 AWS EC2 상태는 SSH **읽기 전용** 점검에서 합성 `/healthz` 200을 확인했다. [분리 호스트 백업 후보](run_remote_backup.py)는 작성했으나 **원격 파일 전송/복원 실행은 도구 안전 검사에 의해 BLOCKED_TOOL_SAFETY**. 다른 경로로 우회하지 않았다. 오프호스트 백업 실증 및 운영 데이터 보호는 미달성.

## boundary-local-001~003 및 local-recovery-003 (2026-11-30 KST)

- [합성 경계 상세](evidence/boundary-local-003/summary.md) / [최종 원시 결과](evidence/boundary-local-003/result.json): **29/29 PASS**. PostgreSQL17 스냅샷을 고정한 상태에서 별도 writer의 DB/이미지 변경, 라이브 이미지 혼합 거부, 버전 고정 이미지와 새 PG 복원, 읽기 전용 마운트 실제 쓰기 거부 및 저장소 없음/용량/권한 장애 주입, 복원 후 보관 경계와 안전 재적용을 확인했다. 최초 [001](evidence/boundary-local-001/result.json) 25/27 FAIL(실험용 백업 이름), 수정 뒤 [002](evidence/boundary-local-002/result.json) 27/27 PASS, 003 강화 29/29.
- DB 작품 행에 `image_sha256`를 고정해 DB-이미지 혼합 버전이 서명되지 않은 manifest 검증만 통과하는 문제를 차단한다. [기존 복원 회귀 003](evidence/local-recovery-003/result.json) **26/26 PASS**, SP-09 Python 단위 **34/34 PASS**.
- 09-E: 실제 복원 PG의 가상 UTC 시계 기준 클릭 7일, 오류 14일, 완료 신고 90일, 감사/일별 집계 1년 정리: 합성 **17건→12건**, 만료 직전 5건 삭제/경계 및 직후 보존/미처리 신고 보존, 재실행 멱등. 윤년 달력 연도 경계 1건 실측. 실제 일수 경과 및 자동 스케줄러는 미검증.
- **남은 게이트:** 오프호스트 스토리지·실제 ACL/암호화·영구 신뢰 sequence·일일 자동 백업·월간 복구·운영 이미지/CDN 경합·정책 승인 및 운영 데이터·RPO/RTO 실측은 **NOT_RUN**. 로컬 마운트 쓰기 거부를 운영 저장소 권한 증명으로 해석하지 않는다. **SP-09 IN_PROGRESS**, 공개 승인 불가.

## local-recovery-001/002 (2026-11-30 KST)

- [최신 원시 결과 002](evidence/local-recovery-002/result.json)와 [상세 요약](evidence/local-recovery-002/summary.md): 개발 PC Docker의 일회용 PostgreSQL 17 **26/26 PASS**, 기존 001도 **26/26 PASS**.
- **09-A 일부:** 백업 덤프 **3,891 bytes**, 이미지 5개와 작업 행 해시/참조 manifest; 백업 파일·이미지는 PG 볼륨 밖의 별도 임시 폴더에 보관. 가상 10일 기록에서 최근 7개 유지/3개 만료, 누락된 6일 탐지. 실제 매일 자동 실행·백업 저장소의 서버 외 분리·접근 권한·7일 경과 관찰 **NOT_RUN**.
- **09-B 일부:** 분리된 새 PG 컨테이너 및 두 번째 이름 지정 볼륨으로 실제 pg_restore, 5건과 이미지 참조 SHA 검사. 백업 후 변경이 반영되기 전 DB 5개를 검증하고, 복원 대상의 새 행/이미지 공개 후보 검증을 수행.
- **09-C 일부:** 백업 이후 숨김(작품 2), 삭제(3), 계정 삭제(소유자 2와 작품 4), URL 차단(5) 적용. 백업 자체 복원은 안전 상태가 오래되어 공개 **거부**, 최신 HMAC 확인 후 복원 DB 트랜잭션에 재적용. 최종 공개 후보 **작품 1개·이미지 1개**, 세대 103 → **105**(안전 sequence 104), 삭제·차단 이미지 공개 후보 **0개**.
- **09-D 일부:** 덤프 변조·이미지 누락/손상, 최신 안전 기록 누락/지연/서명 변조, 백업 manifest 행 대조 실패 시 공개 중단. 실제 서버 권한 장애·백업 도중 DB/이미지 경합·독립 외부 저장소 실패 **NOT_RUN**.
- **09-E 일부:** 7일 백업 보관을 가상 날짜 10개로만 검증. 방문·클릭·신고·오류·감사 보관 정책의 실제 만료 작업 **NOT_RUN**.
- **09-F 일부:** 002의 합성 백업 구간 **0.562초**, 복원·안전 재적용 구간 **1.141초**. 001은 각각 0.594초·1.219초. 운영 RPO 24시간/RTO 60분·별도 장비 성능·월 1회 운영 자동화 **NOT_RUN**, 두 수치는 잠정 제안 목표다.
- 실행 후 자체 Docker 컨테이너·네트워크·볼륨 잔존 **0**, 임시 백업 폴더 제거. **P1 실제 복구/공개 승인 불가**. 상세 남은 게이트는 [실험 결과](evidence/local-recovery-002/summary.md), 절차는 [복구 런북](RECOVERY_RUNBOOK.md).

## trust-domain-001 — 서명 원장과 외부 신뢰 하한의 실패 도메인 분리 (2026-12-01 KST)

- [실제 일회용 파일 증거](evidence/trust-domain-001/summary.md): 별도 서명된 high-water mark를 유지하면 기존 HMAC 원장+checkpoint를 정상 과거본으로 함께 롤백해도 거부함을 확인했다. 누락·손상·키 불일치·하한 역행을 포함해 **8개 검증 PASS**.
- **`GAP_CONFIRMED` 1건:** 서명된 안전 하한까지 원장·checkpoint와 같은 장애 도메인으로 공동 롤백하면 과거 sequence 104/공개 세대 103을 유효 상태로 재승인한다. 실패를 PASS로 바꾸지 않으며 SP-09 전체 `IN_PROGRESS` 유지. 실제 독립 불변 오프호스트 저장소/ACL·영구 키·다중 writer 원자적 갱신/재해 복구 **NOT_RUN**, 기존 원격 전송 `BLOCKED_TOOL_SAFETY`는 그대로다.

## monotonic-floor-002 — 외부 신뢰 하한의 CAS·게시 중단 계약 검증 (2026-12-01)

- [합성 실제 실행과 미해결 위험](evidence/monotonic-floor-002/summary.md): 독립 저장소의 *계약*을 모형화하여 `GET` floor 최신값과 `POST` 예상 revision을 통한 CAS, 하한 선행 갱신→원장 미완료·checkpoint 미완료 공개 거부, 정상 checkpoint 복구, 서명된 과거 head 재생 차단, API 장애 fail-closed와 응답 유실 뒤 상태 재확인 **9/9 PASS**. 동시 writer **8개 중 1개만 CAS 성공**, 로컬 단위 **8 PASS**.
- 이 코드는 외부 원격 서비스가 아닌 단일 PC 메모리 시뮬레이터이다. 기존 서명 하한·원장 공동 rollback **1 GAP_CONFIRMED는 미해결**이며 오프호스트 ACL·독립 장애 도메인·영구 키/상태·실제 CAS·Cloudflare 안전 공개 결속은 **NOT_RUN**, 실제 전송 `BLOCKED_TOOL_SAFETY` 유지. SP-09 전체 `IN_PROGRESS`.

## monotonic-floor-003 — 독립 로컬 재실행 (2026-12-01)

- [신규 원시 증거](evidence/monotonic-floor-003/summary.md): 8명 동시 writer 1명 CAS 승자·floor 선행 게시·오류·역행·재생 차단을 **9/9 PASS**로 재확인. 원시 결론 `PARTIAL_PASS_PRIOR_GAP_REMAINS`; ledger·checkpoint·floor를 **모두 공동 롤백하면 기존 `GAP_CONFIRMED`가 재현 가능한 구조**이다. 독립 오프호스트 영구 신뢰 anchor·실제 ACL/서명 키·복구·다중 호스트 CAS 및 공개 게이트 실증은 `NOT_RUN`, 원격 전송 `BLOCKED_TOOL_SAFETY` 유지.

## sqlite-floor-local-001 — 실제 SQLite 파일·프로세스 간 단조 floor (2026-12-01~02 KST)

- [검증 증거](evidence/sqlite-floor-local-001/summary.md): [PR #45](https://github.com/kjs83036/codygallery/pull/45) CI 통과·main 병합. 로컬 분리 폴더의 제한 ACL SQLite 기존 파일에 `BEGIN IMMEDIATE`·FULL 동기화·연결 SHA 히스토리 적용; 재시작/6개 독립 프로세스 writer 동시 CAS **성공 1·충돌 5**, 손상/권한 실패 시 공개 거부, 신규 **12 PASS·1 SKIP·8 subtests**. **원장·체크포인트·SQLite floor 전부 과거 파일로 공동 롤백하면 구 상태 허용 GAP_CONFIRMED 유지**. 외부 불변 저장소와 키·실운영 다른 호스트/복구는 **NOT_RUN**, 이전 원격 전송 `BLOCKED_TOOL_SAFETY`; SP-09 `IN_PROGRESS`.

## local-revalidation-20261202 — 신뢰 하한 및 checkpoint 회귀 재확인

- [재검증 기록](evidence/local-revalidation-20261202/summary.md): 로컬 `codygallery-sp01` Python에서 floor·외부 CAS 모형·서명 checkpoint 관련 테스트 **35 PASS / 1 SKIP / 8 subtests PASS**. 운영 환경·독립 영구 신뢰 하한 실증은 아님. 기존 공동 rollback **GAP_CONFIRMED**, 외부 실증 **NOT_RUN/`BLOCKED_TOOL_SAFETY`**, SP-09 **IN_PROGRESS** 유지.
