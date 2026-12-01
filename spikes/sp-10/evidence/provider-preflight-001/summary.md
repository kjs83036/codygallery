# SP-04/SP-10 공급자 삭제 대상 사전 게이트 — read-only 001 (2026-12-01 KST)

- 대상은 기존 합성 프로젝트 `codygallery-sp10-20261130a` 하나와 [고정 기준 인벤토리](../history-removal-002/provider-deployments.json)의 Production 배포 3건이다. 현재 보호할 ID `23f0d23b-7bd3-4e60-8314-292ef74cc9e3`, 과거 후보는 `8c70d695-6724-4ae6-acfe-06948f9037e5` 및 `1c5eac80-3868-4dfa-8230-8e7b15e014c5`다.
- [실제 실행 결과](result.json): 인증된 로컬 Wrangler 4.169.1에 **읽기 전용 deployment list**를 다시 요청한 결과 기존 인벤토리의 3개 전체 UUID·production/main/source·고유 URL이 일치했다. 모든 검사는 삭제 명령 없이 종료했다. 실행 시각은 JSON의 `observed_utc`를 기준으로 한다.
- **게이트 결과 `BLOCKED`:** `provider_active_identity_unverified`, `historical_aliases_unverified`. CLI 목록의 최신 표시 순서와 동일 바이트 HTTP 200만으로 활성 production ID 및 옛 배포의 활성 alias 부재를 독립적으로 입증할 수 없다. `delete_executed=false`, `deletion_approved=false`.
- [`provider_removal_preflight.py`](../../provider_removal_preflight.py)는 기존 배포 3개 전체 UUID·source/branch/환경과 공급자 프로젝트 API의 `canonical_deployment`, `latest_deployment`, `domains`, 과거 배포별 `aliases`가 모두 일치해야 `PASS_PRECHECK_ONLY`로 판정한다. 미확인 정보·새 배포·production 변경·alias 연결 시 fail-closed한다. 통과해도 실제 삭제 승인이나 안전한 CDN 전파 완료를 의미하지 않는다.
- [`cloudflare_provider_snapshot.py`](../../cloudflare_provider_snapshot.py) 및 [보호된 GitHub 환경의 읽기 전용 워크플로](../../../../.github/workflows/sp10-provider-readonly-preflight.yml)는 기존 Environment Secret을 사용해 프로젝트·전체 production 목록·옛 배포 상세를 **GET만**으로 조회하고 결과에서 API 토큰·계정 ID 및 기타 원시 속성을 제거하도록 구현했다. 로컬에서 실제 REST 조회기는 `protected_cloudflare_credentials_unavailable`로 종료했으며, 인증을 우회하거나 값을 추출하지 않았다. **신규 GitHub 워크플로 실행/Environment 승인/공급자 REST 실제 신원 확인은 NOT_RUN**.
- 로컬 회귀: SP-10+SP-04 **135 PASS**, 관련 Python 컴파일 및 Git diff 공백 검사 PASS. 보호 환경의 원격 API 실행·권한 축소·기존 고유 URL 제거의 성공 증거로 간주하지 않는다.

## 다음 단계와 금지 경계

- 새 워크플로를 보호된 `main`에 반영한 뒤 기존 GitHub Environment의 승인 절차에서 API 신원 조회를 실행한다. 공급자 REST `canonical_deployment.id`·`latest_deployment.id`와 과거 2건의 `aliases=[]`, 정확한 도메인, 전체 배포 목록을 확인하고 바이트/원격 재조회와 결속한다.
- 공급자 신원·alias가 확인돼도 실제 삭제 전에는 새 목록을 다시 조회해 경합 여부를 판단하고, `t0`/`t_verified`/타 PoP/복귀 조건을 검증해야 한다. 기존 증거용 프로젝트는 보존하며 `--force`, API `DELETE`·purge·rollback은 이번 실행에서 모두 **NOT_RUN**이다.
- 기존 관리자/로컬 Wrangler Pages Write 경로의 CI 우회 **FAIL 유지**. 서비스 공개는 계속 보류한다.
