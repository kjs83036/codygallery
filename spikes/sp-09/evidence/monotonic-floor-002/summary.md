# monotonic-floor-002 — 외부 단조 신뢰 하한 API 계약 로컬 시뮬레이션

- **2026-12-01 KST**, SP-09/09-C·D 및 [D-006](../../../../docs/DECISIONS.md). [원시 결과](result.json) · [API 계약/시뮬레이터](../../monotonic_floor_api.py) · [실행기](../../run_monotonic_floor_sim.py) · [단위 회귀](../../tests/test_monotonic_floor_api.py). 새 코드만 사용, Python 3.12.10·임시 로컬 파일·동일 프로세스 메모리 floor. 실제 HTTP 서버 또는 오프호스트 호출 없음.
- **최종 실행 결과:** **9/9 합성 시나리오 PASS**, `PARTIAL_PASS_PRIOR_GAP_REMAINS`. 동시 writer 8개를 같은 revision으로 경합시켜 **CAS 성공 1·충돌 7**, 이후 revision 2·sequence 105를 확인. sequence 역행은 거부. API 모델은 `GET /v1/floors/{scope}`의 최신 floor 조회 및 `POST /v1/floors/{scope}/cas`의 `expected_revision` 조건부 단조 갱신·head SHA-256 결속 계약을 명시한다.
- **floor 선행 갱신 후 부분 실패:** 최신 floor가 `105`인데 원장이 `104`인 상태, 원장 항목만 `105`까지 추가되고 checkpoint가 `104`에 머무는 상태 모두 공개 게이트 **`checkpoint_rollback_detected` 거부**. 동일 staging 후보로 게시를 재개한 뒤에만 로컬 검증 허용. `104`의 정상 서명 checkpoint 재생은 floor `105`에서 거부.
- **조회/응답 장애:** floor GET 불가 시 **`external_floor_unavailable` 거부**, 조회 재개 후 정상 검증. CAS는 floor 갱신 후 응답을 잃을 수 있으므로 같은 CAS를 무조건 반복하지 않고 GET으로 `sequence/head_sha256`을 대조, 아직 게시 전인 로컬 원장을 차단한 뒤 동일 후보 게시로 회복. 인증된 2차 GET에서 revision이 바뀌는 경우도 단위 회귀에서 거부.
- **검증:** `python -m unittest discover -s spikes/sp-09/tests -p test_monotonic_floor_api.py -v` **8/8 PASS**, Python 구문 검사 PASS. 이전 [`monotonic-floor-001`](../monotonic-floor-001/result.json) 9/9 초기 증거는 보존, 이번 최종 002에서 staging의 서명 checkpoint와 API floor의 정확한 SHA 결속을 추가로 검증했다.

## 현재 효력과 미실증

- 지난 [trust-domain-001](../trust-domain-001/summary.md)의 **세 저장소 공동 rollback `GAP_CONFIRMED`는 그대로**이다. 단위 테스트에서도 API를 옛 스냅샷으로 재생성하면 옛 checkpoint가 다시 허용됨을 확인했다. 메모리 CAS의 단일 프로세스 안전성을 실제 외부 영구 floor 보호로 간주하지 않는다.
- 실사용 외부 API, 독립 호스트·실제 불변 저장소/ACL, 하한 갱신의 재해 복구·진짜 영구 저장, 다중 프로세스/호스트의 선형화 보장, 외부 키·신원 인증·리플레이 방지, CDN 공개 활성화와 원장/floor 사이 분산 원자성, 캐시/수신 응답 갱신 경합은 **NOT_RUN**. 오프호스트 파일 전송은 기존 **`BLOCKED_TOOL_SAFETY`** 유지.
- **안전한 후속 게이트:** 사용자 소유의 별도 저장소/권한·키 보관을 확정하고 검증 가능한 무캐시 인증 읽기와 원자 CAS·불변 이력·복구 정책을 구현, 중복/결과 불명 요청을 재조정한다. 서로 다른 권한·물리 장애 도메인에서 복구와 공동 rollback, 별도 공개 활성화까지 검증한 뒤 SP-09 상태를 재평가한다. 현재 SP-09 **IN_PROGRESS**.
