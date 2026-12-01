# SP-04/SP-10 과거 배포 별칭 독립 조회·이중 읽기 게이트 (2026-12-01 KST)

## 읽기 전용 현장 조사

- 기준 [승인된 공급자 원시 응답](../provider-preflight-002/summary.md): 프로젝트의 `canonical_deployment`·`latest_deployment`는 모두 `23f0d23b-7bd3-4e60-8314-292ef74cc9e3`이며, 과거 두 Production 배포 `1c5eac80`·`8c70d695`의 `aliases`는 모두 **null**이다.
- 기존 Microsoft Edge Cloudflare 대시보드에서 전용 `codygallery-sp10-20261130a` 배포 페이지를 조회한 결과 Production **3개**(최신 `23f0d23b`, 과거 `8c70d695`·`1c5eac80`)와 환경 `main`을 확인했다. 과거 `1c5eac80`의 배포 세부 페이지는 동일한 전체 UUID, Production, 고유 배포 URL을 표시했다. **설정** 탭에는 프로덕션 분기 `main`, **사용자 설정 도메인** 탭에는 사용자 설정 도메인이 아직 추가되지 않은 상태를 확인했다. 읽기 외 설정·삭제·롤백 명령은 실행하지 않았다.
- 이 UI 정보는 별도 사용자 설정 도메인이 없다는 사실을 보강하지만, **과거 배포의 모든 branch/preview alias 미연결을 입증하지 않는다.** 해당 alias의 실제 상태는 여전히 **BLOCKED**다. Cloudflare는 고유 배포 URL이 새 버전 전환 이후에도 유지되고, branch alias는 preview 배포에서 이동할 수 있다고 설명한다. [공식 문서](https://developers.cloudflare.com/pages/configuration/preview-deployments/).
- 기존 Wrangler의 읽기 전용 `deployment list`를 재조회한 결과 동일한 Production 배포 3건의 ID/branch/source/고유 URL이 기준 인벤토리와 일치했다.
- [원시 HTTP 재조회](remote-history/responses.csv) / [요약](remote-history/summary.json): canonical의 `/`·`/catalog.json` 3회씩 **6/6 정확 바이트 PASS**, 과거 2개 고유 배포의 두 경로 3회씩 **12/12 HTTP 200**, 제거 성공 **0/12 FAIL**(전체 6/18). 원격 삭제·차단은 진행하지 않았다.

## 안전 게이트 개선과 남은 제약

- `provider_removal_preflight.inspect_double_read`는 공급자 프로젝트·전체 production 목록·과거 배포 상세를 **연속 두 번 확인**한 뒤, 한 번이라도 대상/별칭/도메인 불일치 또는 두 시점 간 상태 변경이 있으면 `BLOCKED`로 끝난다. `cloudflare_provider_snapshot.py`는 보호된 Environment 토큰으로 **GET만 두 차례** 수행하고 비밀 제외 결과·상태 비교를 남기도록 수정했다.
- 기존 실제 `aliases:null`을 두 번 받더라도 `aliases=[]`로 자동 해석하지 않으므로 **삭제 전 검토는 계속 차단된다.** 테스트는 과거 증거의 null, canonical 변경, 예상 밖 domain, 재조회 중 alias 연결·배포 변경을 포함한다.
- **비원자성 경계:** API 두 차례 GET의 안정성은 바로 이후 상태 변경 방지를 보증하지 않는다. 실제 삭제 작업은 다시 최신 시점 대상/안전 원장/발행 정지를 확인하고 변경 가능 시점에 따라 fail-closed 처리해야 한다. 이 검사만으로 삭제·캐시 완전 제거·복귀를 승인하지 않는다.
- `t0`(삭제 요청), `t_block`(최초 차단), `t_last_seen`(마지막 노출), `t_verified`(최종 확인), `t_resume`(복귀)은 **실제 삭제를 실행하지 않았으므로 모두 NOT_RUN**. 독립 PoP/브라우저 및 활성 preview alias 분리 게이트도 NOT_RUN이다.
- 사용자 데이터·운영 Pages·기존 증거용 배포·Cloudflare 도메인/설정·AWS/Neon은 변경하지 않았다. 관리자 직접 Pages Write 우회 **FAIL**, P0 IN_PROGRESS 및 공개 보류 유지.

## 원격 이중 조회 실행 상태

- [PR #14](https://github.com/kjs83036/codygallery/pull/14)가 필수 CI 두 작업 성공 후 `main` **`87627e62f5e5486562e90bad1a177ffb3da584ce`**에 병합됐다. `main`에서 [GET 전용 이중 조회 #46563158296](https://github.com/kjs83036/codygallery/actions/runs/46563158296)를 실제 시작했고, 확인 시 GitHub Environment `sp10-pages-probe`의 승인 대기 **`waiting`**이다. **공급자 API 이중 GET 실제 실행은 NOT_RUN**, 기존 단일 GET #46559396901 및 UI/HTTP 증거와 구분한다.
- GitHub Environment 승인 및 두 GET의 원격 아티팩트를 실제 확인하기 전에는 공급자 시점 간 변화 여부를 PASS로 보고하지 않는다. 승인 후에도 `aliases:null`이 이어지면 **BLOCKED가 정상**이며 삭제는 진행하지 않는다.
