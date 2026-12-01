# SP-04/SP-10 과거 Pages 고유 URL 제거 게이트 — 읽기 전용 재검증 (2026-12-01 KST)

- 대상: 기존 합성 증거용 `codygallery-sp10-20261130a`의 canonical 및 과거 고유 배포 `1c5eac80`, `8c70d695`. 비교 원본은 [승인형 CI 후보](../pages-ci-deploy-001/candidate) 두 파일이다. Cloudflare 인증은 배포 목록의 **읽기 전용 조회**에 사용했으며, 쓰기·삭제·purge·롤백은 실행하지 않았다.
- [`cloud_pages_probe.py`](../../cloud_pages_probe.py)에 `--expect-history-removed` 모드를 추가했다. canonical의 `/`·`/catalog.json`은 정확한 후보 바이트가 200이어야 하고, 구 고유 주소의 두 경로는 **404/410과 안전한 오류 본문**이어야 PASS다. 리다이렉트는 따라가지 않고 실패로 판정하며, 응답 본문은 1 MiB 이내에서 확인한다. 일반 바이트 일치 모드는 유지했다.
- 최초 [001 원시 CSV](../history-removal-001/responses.csv)·[요약](../history-removal-001/summary.json) **3/18 PASS, 전체 FAIL**: `/index.html`의 공급자 `308 → /` 정규화를 제거 실패로 처리해 canonical 3건도 실패했다. 이 진단은 기록으로 보존한다.
- 보정 후 [002 원시 CSV](responses.csv)·[요약](summary.json) **6/18 PASS, 전체 FAIL**. canonical `/`·`/catalog.json`은 각각 3/3 정확한 바이트로 6/6 PASS. 이전 두 배포의 `/`·`/catalog.json`은 각각 3/3씩 **총 12/12 HTTP 200·과거 합성 파일 바이트 일치**로 노출 지속. 따라서 **과거 고유 URL 제거 조건 0/12 PASS**다.
- 후속 Cloudflare Wrangler 4.169.1의 인증된 **읽기 전용 deployment 목록 조회 PASS**. [비밀·계정 경로를 제외한 인벤토리](provider-deployments.json)에 전용 프로젝트의 Production 3개 전체 UUID와 branch/source/고유 URL을 기록했다. 신규 후보 `23f0d23b-7bd3-4e60-8314-292ef74cc9e3`(source `e3ea6a7`), 과거 `8c70d695-6724-4ae6-acfe-06948f9037e5`, `1c5eac80-3868-4dfa-8230-8e7b15e014c5`(두 개 모두 source `d01a4aa`). CLI 표시 순서와 canonical 바이트는 최신 후보와 일치하지만 **provider의 실제 active production ID·alias 결속을 독립적으로 검증한 것은 아니다**. 전용 프로젝트 외 계정의 실험 프로젝트 3개도 목록상 그대로 존재했다.
- 로컬 회귀: SP-10 테스트 **80 PASS**, SP-04 테스트 **28 PASS**, 컴파일 및 Git diff 공백 검사 PASS. 이 값은 실제 CDN 제거 성공을 의미하지 않는다.

## 미완료 경계와 다음 실행 조건

- **FAIL 유지:** 이전 고유 URL의 완전한 제거·차단이 되지 않았다. 기존 provider 직접 Pages Write 우회 FAIL도 별개로 유지한다.
- **NOT_RUN:** 해당 공급자의 실제 **active production ID·preview alias 결속**을 별도로 확정하는 작업, 실제 삭제 요청의 `t0` 계측과 삭제/캐시 검증, 다른 PoP·독립 네트워크·브라우저/서비스 워커 확인, 최신 독립 안전 원장·rollback과의 통합. 전체 deployment UUID의 읽기 전용 조회는 PASS로 분리한다.
- **BLOCKED:** 인계 지침에 따라 증거용으로 보존한 기존 프로젝트·배포의 삭제/강제 차단은 별도 SP-04 안전 제거 게이트와 영향 검토 전에는 실행하지 않는다. 이 검사기 자체에는 쓰기 기능이 없다.
- 다음에는 [확인된 UUID 목록](provider-deployments.json)을 기준으로 **현재 활성 production 및 alias의 독립 조회**와 삭제 대상/복귀 게이트를 확정한다. 권한 경계는 [CI_PAGES_ACCESS.md](../../CI_PAGES_ACCESS.md)에 따라 별도로 판정한다.
