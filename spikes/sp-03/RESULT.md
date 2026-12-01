# SP-03 결과 — 진행 중

## local-publish-001 (2026-11-30 KST)

- 로컬 합성 [`test-results.xml`](evidence/local-publish-001/test-results.xml) **13/13 PASS**. 최초 미발행 점검 상태, 발행 뒤 실제 로컬 HTTP HTML·JSON 검증, 발행 전 오류 시 이전본 유지, 오래된 발행 재시도 거부, 동시 20 버전 단조 활성화, 비공개 필드·HTML 이스케이프, 스냅샷 무결성 오류 및 활성 manifest 변조 시 점검 상태를 확인했다. `bool`·실수·문자열·0·음수 버전을 거부하며 복구 불능 활성 manifest를 만들지 않는 경계 6개를 추가했다.
- 원래 `local-publish-001`은 단일 프로세스 파일 교체를 검증했다. 후속 통합 실험에서 로컬 공유 디렉터리의 원자적 잠금 디렉터리로 서로 다른 2개 Python 프로세스를 직렬화했으며, 잠금 잔류 시 자동 삭제 없이 발행을 중지하도록 했다. **03-A/B/C/E 일부 PASS**, 실제 CDN·서로 다른 서버의 CAS/fencing·발행 p95/최대 시간·30회 표본은 NOT_RUN.
- SP-03 전체 **IN_PROGRESS**. 로컬 파일 잠금은 동일 파일시스템의 복수 프로세스에만 유효하며 실제 Cloudflare CDN 원자성은 입증하지 않는다. 과거 공개 artifact·브라우저/서비스 캐시 제거는 [SP-04](../sp-04/RESULT.md)에서 계속 검증한다.

## outbox-local-001~007 (2026-11-30 KST)

- 최초 [`outbox-local-001`](evidence/outbox-local-001/result.json): 격리 PG17 → 단일 코디네이터 → 로컬 HTTP **22/22 PASS**.
- [`outbox-local-002`](evidence/outbox-local-002/result.json)·[`outbox-local-003`](evidence/outbox-local-003/result.json): PostgreSQL 초기 준비 메시지와 실제 SQL 실행 준비 사이 차이로 **FAIL(0/0 실행, 정리 PASS)**. 재현 증거를 보존하고 SQL `SELECT 1`/트랜잭션 DDL 준비를 확인하도록 수정했다.
- [`outbox-local-004`](evidence/outbox-local-004/result.json): 초기 문제 해결 및 이전 token/중복 버전 방어 추가, **26/26 PASS**.
- [`outbox-local-005`](evidence/outbox-local-005/result.json): Python 최적화 `-O`에서도 완료·재시도 처리가 유지되고 IO 오류·재시작·중복 검사 **28/28 PASS**.
- [`outbox-local-006`](evidence/outbox-local-006/result.json): 로컬 HTML/catalog HTTP `200`과 DB 이벤트 payload 일치를 **ACK 전 필수 확인**으로 변경하여 `python -O` **28/28 PASS**.
- **최신 [`outbox-local-007`](evidence/outbox-local-007/result.json): 28/28 PASS** (`python -O`), 생성 Docker 컨테이너·볼륨·네트워크 정리 확인. 동시 소비 12개 중 1개만 선점, 실패 재시도, lease 만료/token fencing, 오래된 이벤트 `superseded`, 발행 뒤 ACK 직전 중단·다른 Publisher 인스턴스 재시작, 긴급 차단 후 안전 재발행, DB rollback·중복 업데이트 방지를 확인했다.
- 별도 [`publisher 회귀`](evidence/outbox-local-007-publisher-tests.xml) **26/26 PASS**: SP-03/04 전체 테스트, 같은 파일시스템의 독립 Python 발행 프로세스 2개 충돌, 잠금 확인 실패 시 fail-closed, 발행 실패 때 임시 스냅샷 제거, 단일 HTTP 프로세스의 진행 중 응답/긴급 차단 경합을 포함한다.
- 단일 코디네이터·가상 시계·일회용 DB/공유 로컬 파일 경로의 **SP-02/03/04 연계 일부 PASS**이며 각 실험 전체 **IN_PROGRESS**. 별도 호스트와 공급자 CDN·분리 저장소의 원자적 CAS·실제 OAuth/관리 권한·이미지/백업·운영자 알림은 NOT_RUN. 상세 [실험 계약](OUTBOX_INTEGRATION.md).

## 후속

실제 예약 작업 lease·재시도 및 멀티프로세스 DB fencing과 HTTP 검증 실패/복구 시험을 확장한 뒤, 폐기 가능한 테스트 Cloudflare Pages 프로젝트에서 정확한 공개 manifest/캐시·이전 고유 URL을 검증한다. 최종 완료 표시는 실제 공개 URL 검증 이후로 제한해야 한다.

2026-12-02 [process-recovery-001](evidence/process-recovery-001/summary.md): 실제 별도 소비자 프로세스 ACK 직전 비정상 종료 및 독립 프로세스 2개 재실행 경합을 추가해 격리 PG17/루프백 HTTP **32/32 PASS**, 관련 pytest **101 PASS**, 정리 확인. lease 시계는 가상이며 잠금 보유 중 종료/실제 스케줄러/멀티호스트 CAS·CDN 실증은 NOT_RUN. 전체 IN_PROGRESS.

최종 소스 [process-recovery-002](evidence/process-recovery-002/summary.md) 재실행 **32/32 PASS**, 정리 확인.
