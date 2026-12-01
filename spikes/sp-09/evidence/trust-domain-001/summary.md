# trust-domain-001 — 독립 신뢰 하한의 로컬 실패 도메인 경계

- **날짜:** 2026-12-01 KST. **범위:** 단일 개발 PC의 일회용 파일 시스템·합성 이벤트만. [원시 결과](result.json) · [실행기](../../run_trust_domain_failures.py). 외부 URL·Cloudflare·AWS·Neon·Discord에 요청하거나 변경하지 않음.
- **검증:** Python 3.12.10의 실제 파일로 HMAC 서명 원장·checkpoint와 별도 HMAC 서명 trusted-floor를 생성. `sequence 104→105`, 공개 세대 `103→106`을 게시하고 저장소별 파일을 과거 복사본으로 바꿔 로딩 결과를 검사했다. **8건 PASS**, 원장·체크포인트 정상, 최신 원장 누락 거부, checkpoint 단독 과거 복귀 거부, 원장+checkpoint 동시 과거 복귀 시 별도 최신 하한을 통한 거부, 하한 누락·손상·키 불일치·하한 역행 거부.
- **확인된 위험 1건 (`GAP_CONFIRMED`):** 원장·checkpoint·서명된 trusted-floor를 **모두 과거 정상 복사본**으로 되돌리면 과거 `sequence=104`, `public_generation=103`이 다시 승인된다. 서명 검증만으로 서명된 이전 상태의 재생 공격을 구별할 수 없다. 성공 건수에 포함하거나 전체 SP의 PASS로 간주하지 않는다.
- **범위 한계:** 세 폴더는 한 PC·동일 OS 사용자 권한에 존재하며 실제 물리/계정/스토리지 장애 도메인 분리, 오프호스트 ACL·불변성, 영구 키 및 서명 하한의 독립 보존, 여러 writer의 compare-and-swap·동시 게시, 장애 시 원자적 동기화·복구는 **NOT_RUN**. 해당 구현은 합성 실험 전용이다. 기존 오프호스트 전송 `BLOCKED_TOOL_SAFETY`를 유지한다.
- **안전한 재개 조건:** 운영 서버 밖의 소유·격리 가능한 저장소와 권한/복구 경계 확인, 최소 sequence·공개 세대 하한의 rollback 방지 보관과 키 복원 계획, fail-closed 초기화 및 다중 writer 원자적 갱신 계약을 먼저 결정. 승인된 별도 환경에서 백업/원장/하한 각각 장애 주입 후 새 환경 복구를 검증한다. SP-09 전체 `IN_PROGRESS`이며 공개/운영 복구 승인 아님.
