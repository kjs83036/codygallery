# SP-10 결과 — IN_PROGRESS

## local-release-001/002 — 로컬 HTTP·합성 CI 영수증·안전 롤백 (2026-11-30 KST)

- [원시 결과 001](evidence/local-release-001/result.json): 최초 **14/15 PASS, 1/15 FAIL**. 오래된 안전 세대 롤백에서 실제로는 **차단 URL 재노출을 먼저 거부**했지만 테스트가 안전 세대 후퇴 오류만 기대해 결과 판정 1건이 실패했다. 게이트의 차단 자체는 성공했으며 기대 오류를 정확히 바꿔 재검증했다.
- [최종 원시 결과 002](evidence/local-release-002/result.json): **15/15 PASS**. 일회용 HTTP 127.0.0.1에서 합성 /·/catalog.json 200, 직접 과거 스냅샷 경로 404, 최신 안전 sequence/차단 URL 갱신 후 503, 새 안전 후보 재배포 후 200, 과거 복원/CI 실패·잘못된 SHA/비호환 DB schema 배포 거부, 운영 점검 모의 503 및 안전 복귀 확인. 실행 종료 후 임시 아티팩트/리스너 정리. **클라우드 공개·실제 배포는 실행하지 않았다.**
- [합성 배포 게이트 단위](tests/test_release_gate.py): CI 필수 검사 성공/실패/누락, 정확한 tested SHA/산출물 SHA, 불변 스냅샷 변조, 차단 URL/HTML·카탈로그 불일치, 안전 세대·스키마 롤백, 손상 활성 포인터·보수적 재초기화 **36 PASS**. [CI 후보 생성 회귀](tests/test_ci_candidate.py) 3 PASS, [workflow 정책 회귀](tests/test_ci_workflow_policy.py) 3 PASS. SP-10 관련 **42 PASS**.
- [로컬 결과 요약](evidence/local-release-002/summary.md): SP-03/04/09/10 전체 **223 PASS / 1 SKIP**(기존 Windows symlink 권한 제한). 컨테이너·실서비스 리소스는 변경하지 않았다.
- [로컬 CI 후보](evidence/local-ci-candidate-001/candidate.json): 실제 로컬 Git HEAD에 결속한 합성 아티팩트를 생성했다. 영수증 및 GitHub 서버측의 해당 커밋 테스트 결과를 증명하지 않으며 공개를 승인하지 않는다.
- [실제 GitHub Actions 실행 #46432904950](evidence/github-actions-001/summary.md): **run completed/success**, SHA bdcdb03, 필수 테스트·합성 후보 작업 둘 다 성공. GitHub Ubuntu 단위 **222 PASS/2 SKIP**, 로컬 HTTP 리허설 **15/15 PASS**. 합성 candidate 아티팩트를 실제 내려받아 commit·파일 바이트/manifest SHA-256이 CI 작업 로그와 일치함을 확인했다. **실제 서비스 배포는 하지 않았다.**

## github-actions-002 / cloud-release-001 — 필수 CI 보강·Django 운영형 보안·실제 격리 rollback (2026-11-30 KST)

- [GitHub Actions 002](evidence/github-actions-002/summary.md): HEAD `d01a4aa`의 run **#46438842655 completed/success**. `필수 합성 테스트`와 `합성 후보 생성 (배포하지 않음)` 모두 success, GitHub Ubuntu 회귀 **226 PASS / 2 SKIP**, HTTP 릴리스 리허설 **15/15 PASS**. 내려받은 후보 ZIP과 같은 HEAD에서 재생성한 `index.html`/`catalog.json`/manifest 바이트 및 digest가 일치했다.
- CI workflow에 `merge_group`을 추가하고 필수 테스트 안에서 SP-01 Django `check --deploy`를 실행한다. 운영형 합성 설정은 Security/CSRF/X-Frame 미들웨어, HTTPS redirect, secure cookie, 1시간 HSTS와 강화된 secret key 입력 검증을 사용한다. 실제 커스텀 도메인의 모든 하위 도메인 HTTPS가 확정되기 전 `security.W005/W021`만 명시적으로 보류하며 그 외 보안 경고는 회귀에서 거부한다.
- 로컬 Windows 최종 검증: SP-10 **53 PASS**, SP-01 **9 PASS**, SP-03/04/09/10 통합 **234 PASS / 1 SKIP**, compileall PASS.
- [Cloudflare 실제 격리 rollback](evidence/cloud-release-001/summary.md): 신규 `codygallery-sp10-20261130a`에 같은 검증 후보를 production으로 두 번 배포하고 두 번째→첫 번째 실제 rollback 실행. 초기 고유 URL TLS 준비 실패를 보존했고, rollback 후 canonical·두 고유 URL × 두 파일 × 5회 **30/30 HTTP 200·바이트 일치 PASS**. 두 고유 URL이 계속 접근 가능하므로 rollback은 긴급 제거를 대신하지 않는다.
- [branch-protection-001](evidence/branch-protection-001/summary.md): 사용자 재인증 후 GitHub UI의 `Branch protection rule created.`와 일반 branch API의 `protected=true`를 확인했다. `main`에 `필수 합성 테스트`, `합성 후보 생성 (배포하지 않음)` 두 GitHub Actions check가 `enforcement_level=everyone` required status check로 실제 적용됐다.

## ops-monitor-001~003 — 외부 실패 감지·알림 중복/재시도 후보 (2026-11-30 KST)

- [최종 003](evidence/ops-monitor-003/summary.md): SP-10 전용 Pages canonical 정상 응답과 존재하지 않는 같은 프로젝트 deployment alias의 외부 404를 구분하고, 발행 실패/신규 신고/무료 한도 접근/backend down 네 합성 사건의 첫 알림·중복 억제·delivery 실패 backoff/retry·resolve 후 재발을 **13/13 PASS**했다.
- 최초 [001](evidence/ops-monitor-001/result.json)은 `/index.html` 308 정규화와 미등록 path의 SPA 200 fallback 때문에 **11/13 PASS, 2 FAIL**. 실패를 보존하고 외부 probe 조건을 공급자 실제 동작에 맞게 수정했다.
- **PARTIAL PASS:** 외부에서 unavailable deployment를 감지하는 경로와 합성 알림 원장은 검증했지만 실제 전체 앱 OFF, durable 원장/스케줄러, Discord 실제 전달·수신·실패·중복은 미실행이다.

## local-app-off-001/002 — 실제 로컬 합성 Django 프로세스 종료·복구 (2026-12-01 KST)

- [리허설 002](evidence/local-app-off-002/summary.md): 임시 loopback Django 서버를 실제 실행하고 종료·재시작·재종료해 HTTP 200→연결 오류→200→연결 오류, 합성 알림 첫 발송 대상·중복 억제·복구 후 재발을 **10/10 PASS**. 최초 001도 10/10 PASS, 시작 실패 시 자식 프로세스 정리 보강 후 재확인했다.
- [GitHub Actions run #46449317565](evidence/local-app-off-002/summary.md): Ubuntu에서도 두 필수 job `success`; 실제 내려받은 CI 아티팩트에서 Django OFF·복구 **10/10 PASS**와 릴리스 리허설 **15/15 PASS** 재확인.
- **PARTIAL PASS:** 로컬 실제 Django 전체 앱 OFF는 확인했으나 **실제 AWS/클라우드 앱 전체 OFF 및 독립 외부 감지**, 영구 원장·스케줄러, Discord 실제 전달은 NOT_RUN.

## provider-bypass-001 — Cloudflare 직접 쓰기 우회 경계 (2026-11-30 KST)

- [실제 전용 Pages 실험](evidence/provider-bypass-001/summary.md): `main` protected + required checks 상태에서도 로컬 Wrangler Pages Write만으로 GitHub commit에 없는 합성 바이트를 production에 직접 배포했다. Cloudflare는 Source를 기존 `main` SHA로 기록했지만 그 SHA의 실제 파일과 업로드 바이트 정합성을 검증하지 않았다.
- canonical·고유 deployment URL 최종 **10/10 HTTP 200 / payload SHA 일치 / marker 일치**. 초기 고유 URL TLS 준비 실패 5/5도 보존했다.
- **FAIL:** 현재 공급자 직접 쓰기 권한은 GitHub CI를 구조적으로 우회할 수 있다. 운영 배포 자격증명과 사람/로컬 Pages Write 경계를 별도로 닫기 전 10-A의 provider 강제는 완료가 아니다.

## schema-migration-001/002 — 실제 PG17 schema migration·rollback (2026-11-30 KST)

- [최종 002](evidence/schema-migration-002/summary.md): 일회용 PG17에서 v2→v3 migration, v3→v2 rollback, 데이터 digest 보존, 실패 migration transaction 원상복구, schema v3에서 구버전 앱 rollback 차단을 **13/13 PASS**했다. 컨테이너 정리 PASS.
- 최초 001은 체크 전 Docker 명령 오류로 **FAIL 0/0**이며 원본 결과를 보존했다. 오류 보고를 보강한 뒤 002에서 재현 목표를 완료했다.
- **PARTIAL PASS:** 합성 실제 PostgreSQL schema rollback은 검증했지만 제품 Django migration·운영 DB·동시 쓰기/대용량 lock·backup 기반 복원은 NOT_RUN이다.

## django-migration-001~003 — Django ORM migration 전진·후퇴·실패 원상복구 (2026-12-01 KST)

- [최종 리허설 003](evidence/django-migration-003/summary.md): 새 합성 Django 작품 모델의 `0001_initial → 0002_status → 0001_initial → 0002_status`를 실제 일회용 PostgreSQL 17에서 실행했다. 열·기본값·migration 기록·기존 3행 digest 보존·실패한 DDL/데이터 트랜잭션 원상복구·구버전 앱 배포 차단, `127.0.0.1` 바인딩 및 영구 볼륨 부재를 **17/17 PASS**로 확인했다. 컨테이너 정리 PASS.
- [GitHub CI run #46451296699](evidence/django-migration-003/summary.md)에서도 Ubuntu 전체 **246 PASS / 2 SKIP**, 두 필수 CI job 성공. 실제 다운로드한 리허설 아티팩트에서 Django migration **17/17 PASS·컨테이너 정리 PASS**, 앱 OFF 10/10 및 HTTP 릴리스 15/15 PASS를 확인했다.
- 001은 모델/migration의 자동 생성 필드 선언 불일치로 `makemigrations --check`가 중단된 실패 실행(exit 1, 원시 JSON `IN_PROGRESS`), 002는 **16/16 PASS**. 초기 실패 증거는 보존했다.
- **PARTIAL PASS:** Django ORM의 실제 schema 이동은 사전 합성 모델로 검증했으나 정식 제품 모델·운영 DB에는 적용하지 않았다. 동시 쓰기·대용량 lock 및 백업 기반 실제 제품 복원은 NOT_RUN.

## pages-ci-boundary-001 — 승인형 GitHub 배포 경로·권한 경계 준비 (2026-12-01 KST)

- [설계·검증 기록](CI_PAGES_ACCESS.md): GitHub Environment `sp10-pages-probe` 생성 후 API 재조회. `main`과 같은 보호 브랜치만 배포 가능하며 계정 소유자 승인 필요. 이후 [pages-ci-token-001](evidence/pages-ci-token-001/summary.md)에서 `Pages Write` 계정 토큰 생성 및 GitHub 환경 Secret 2개 등록·조회 PASS, 토큰을 사용한 로컬 `wrangler pages project list`도 PASS. **당시** 실제 Cloudflare CI 배포는 NOT_RUN이었으며 2026-12-01 [승인형 배포](evidence/pages-ci-deploy-001/summary.md)에서 후속 PASS했다.
- [합성 배포 워크플로](../../.github/workflows/sp10-pages-gated-deploy.yml): 수동 실행·보호된 `main`·성공한 CI push run/HEAD/필수 job 확인·소스 바이트와 artifact digest 검사 후에만 Environment를 사용하는 공급자 배포 작업으로 넘어간다. 대상은 전용 `codygallery-sp10-20261130a`로 고정했다.
- [검증 코드](verify_pages_ci.py)와 [보안 회귀](tests/test_verify_pages_ci.py) 추가. 로컬 SP-10 **65 PASS** (계속 추가될 테스트는 최신 실행 결과를 따른다).
- [PR 리뷰 게이트 001](evidence/pr-review-gate-001/summary.md) 후속: Environment 승인 대기 중 `main`이 바뀐 뒤 이전 후보가 배포될 수 있는 경계를 발견해 배포 **직전** 원격 `main` SHA 재조회를 추가했다. 로컬 SP-10 **67 PASS**. 합성 fixture 외 실제 안전 원장/URL 차단·스키마와 Cloudflare production 결과의 원격 증명은 아직 NOT_RUN.
- GitHub push run [#46446763637](https://github.com/kjs83036/codygallery/actions/runs/46446763637), 검증 HEAD `f3ffb37f90a354c39f50dbc2592df45de1aaee9e`: 두 CI job 모두 `completed/success`, Ubuntu 회귀 **245 PASS / 2 SKIP**. GitHub artifact `sp10-synthetic-candidate-46446763637-1`(id `15392416445`)을 직접 내려받아 새 검증기로 manifest·합성 바이트 일치 PASS. 새 수동 배포 워크플로는 `main`에 없어 아직 실제 실행되지 않았다.
- **후속 게이트:** CI용 토큰 발급과 최소 Pages 권한 부여는 완료. [PR 리뷰 게이트 002](evidence/pr-review-gate-002/summary.md)에서 1인 개발 규칙에 맞춰 승인 리뷰 요구 **1→0**만 변경하고 필수 CI 두 개와 관리자 보호 유지 PASS. [PR #1](https://github.com/kjs83036/codygallery/pull/1)은 HEAD `debc493` push/PR CI 모두 PASS 및 `mergeStateStatus=CLEAN`으로 리뷰 차단 해소. `main` 병합과 수동 Pages 배포는 **NOT_RUN**. 기존 사람/로컬 Pages Write가 남아 있어 `CI 전용만 가능`이라는 강제 보증은 불가하며 [provider-bypass-001](evidence/provider-bypass-001/summary.md)의 FAIL 유지.
- Cloudflare 실계정: 계정 범위 `Pages Write` 토큰 1개(2027-03-01 만료), 기존 Wrangler OAuth `pages (write)`, 기존 실험 Pages 프로젝트 4개 그대로. 계정 추가나 실험 프로젝트 삭제·배포는 이번 작업에서 실행하지 않았다.

## main-ci-deploy-001 — 보호된 main 병합·실제 CI·승인 배포 사전 검증 (2026-12-01 KST)

- [PR #1](https://github.com/kjs83036/codygallery/pull/1)을 `main`에 병합해 커밋 `cd589c2b1b8c657c4796ea635d042c6e05a30714` 확정. 브랜치 보호와 required check 유지 확인.
- [실제 main push CI #46461847934](https://github.com/kjs83036/codygallery/actions/runs/46461847934)의 필수 두 작업 모두 success. [배포 workflow #46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236)의 `preflight` success, `deploy`는 **사용자 Environment 승인을 기다리는 waiting**. [증거](evidence/main-ci-deploy-001/summary.md).
- 로컬 SP-03/04/09/10 **248 PASS / 1 SKIP**, SP-01 **9 PASS**, SP-10 compileall PASS. **Cloudflare 실제 CI 배포 및 배포 후 원격 바이트 확인 BLOCKED_USER_APPROVAL/NOT_RUN**.

## django-host-ready-001 — main CI 호스트 DB 초기 연결 실패 조사 (2026-12-01 KST)

- [실패와 수정·로컬 근거](evidence/django-host-ready-001/summary.md): PR #2 병합 후 `main` CI #46463830094에서 실제 PG17 Django migration 단계 `OperationalError`로 **FAIL**, 후보 생성 skipped, 컨테이너 정리 PASS. 원격 원시 아티팩트를 조회했고 최초 실패를 보존했다.
- `docker exec pg_isready` 이후 별도의 **호스트 127.0.0.1 PostgreSQL 인증 연결 확인**을 최대 60회 재시도하는 게이트를 추가했다. 일회용 PG17 실제 migration·rollback **18/18 PASS**, 단위 회귀 3 PASS, 전체 SP-03/04/08/09/10 **262 PASS / 1 SKIP / 27 subtests PASS**.
- **판정:** 이전 CI 실패는 계속 FAIL. 이후 새 보호 `main`의 [CI #46464784447](https://github.com/kjs83036/codygallery/actions/runs/46464784447)는 두 필수 작업 success, 실제 내려받은 Ubuntu 리허설 아티팩트의 호스트 인증 시도 2회 및 Django migration **18/18 PASS·정리 PASS**. 운영 DB·제품 스키마 이전은 NOT_RUN.

## pages-ci-deploy-001 — 사용자 승인 후 GitHub→Pages 실제 배포 (2026-12-01 KST)

- [원시 원격 증거·요약](evidence/pages-ci-deploy-001/summary.md): 성공한 보호 `main` CI #46464784447의 HEAD `e3ea6a7`·합성 후보 manifest/바이트 확인 후 [배포 #46464992801](https://github.com/kjs83036/codygallery/actions/runs/46464992801)에서 사전 검사와 승인 후 Pages 배포 작업 **둘 다 success**. 대상은 `codygallery-sp10-20261130a`, 신규 고유 배포 ID `23f0d23b`.
- **독립 원격 검증:** canonical + 신규 고유 배포 주소의 `index.html`·`catalog.json` 각 5회 **20/20 PASS**. 기존 고유 주소 2곳의 동일 파일 각 3회 **18/18 PASS**로 지속 접근 위험 재확인.
- **부분 PASS:** GitHub Environment 승인형 정상 경로의 CI→Cloudflare 실제 배포와 바이트 무결성 검증 완료. 기존 관리자/로컬 Pages Write 우회 **FAIL 유지**, 실제 안전 원장·차단 상태·제품 배포/복구·CDN 전체 제거는 미완료.

## 게이트

2026-12-01 [provider-preflight-001](evidence/provider-preflight-001/summary.md): 기존 전용 Pages 3개 전체 UUID·production/main/source/URL을 Wrangler로 읽기 전용 재검증해 **인벤토리 일치 PASS**, 독립 활성 production ID 및 과거 alias 확인은 **BLOCKED**. 정확한 공급자 `canonical_deployment`·`latest_deployment`, alias·domains 일치가 없으면 삭제 사전 게이트를 중단하도록 Python 검사기와 [환경 승인형 GET 전용 워크플로](../../.github/workflows/sp10-provider-readonly-preflight.yml)를 구현했다. 실제 보호된 GitHub 워크플로 실행·Cloudflare REST 조회 및 기존 배포 삭제·purge·rollback은 **NOT_RUN**. 고유 URL 노출/관리자 직접 Pages Write 우회 FAIL 유지.

후속: [PR #11](https://github.com/kjs83036/codygallery/pull/11) 병합 `1a10382`, [GET 전용 워크플로 #46559396901](https://github.com/kjs83036/codygallery/actions/runs/46559396901)을 실제 요청했다. 해당 실행은 Environment 승인 **`waiting`** 중이다. 따라서 위의 *워크플로 실행 NOT_RUN*은 작성 시점 기록이며 현재 **dispatch PASS / 공급자 API GET 자체 NOT_RUN**으로 구분한다. 승인·검증 없이 이전 증거 배포 제거를 진행하지 않는다.

최신 후속 [provider-preflight-002](evidence/provider-preflight-002/summary.md): 사용자 승인 후 GET 워크플로는 실제 실행됐으나 `aliases: null` 2건의 증명 부족으로 `completed/failure`(의도된 `BLOCKED`, exit 2). 공급자 `canonical_deployment.id`와 `latest_deployment.id`는 동일한 보호 배포 `23f0d23b`로 **활성 신원 PASS**, 전체 production 3건 ID/source/branch/domain 일치 PASS. 구 alias의 **없음 여부는 미확정**, 직접 고유 URL 제거는 여전히 **0/12 FAIL**(현재 정확 바이트는 6/6 PASS). 이전 `waiting`/GET NOT_RUN은 시점별 기록으로만 남긴다. 실제 삭제/배포/강제 차단/rollback **NOT_RUN**, SP-10 IN_PROGRESS 유지.

다음 [provider-preflight-003](evidence/provider-preflight-003/summary.md): Microsoft Edge 공급자 대시보드에 Production 3건·현재 분기 `main`·사용자 설정 도메인 미등록 관찰. 과거 두 배포의 `aliases:null` 자체는 여전히 **미확정/BLOCKED**. Cloudflare GET을 연속 두 번 조회해 중간에 배포/별칭/도메인 상태가 바뀌면 `BLOCKED`하는 코드와 회귀를 추가했고 로컬 SP-04/10 **144 PASS**. HTTP 재조회 canonical 6/6 정확 바이트, 구 URL 12/12 접근으로 제거 **FAIL**. 두 조회만으로 실제 삭제를 허용하지 않으며 t0·복귀·타 PoP 실증은 **NOT_RUN**.

승인 후 [provider-preflight-004](evidence/provider-preflight-004/summary.md): 보호된 GitHub [이중 GET #46563158296](https://github.com/kjs83036/codygallery/actions/runs/46563158296) 실제 실행. 공급자 프로젝트·3개 Production 배포·과거 2개 상세 **1차/2차 완전 동일 PASS**(`provider_state_stable=true`), 현재 `canonical_deployment=latest_deployment=23f0d23b` 유지. 두 시점 모두 옛 배포 `aliases:null`로 **별칭 부재 BLOCKED**. GitHub `completed/failure`/exit 2는 의도된 차단이며 배포 실패가 아니다. 실제 데이터 회귀 포함 로컬 SP-04/10 **145 PASS**. 삭제·purge·롤백 NOT_RUN, 기존 구 고유 URL 제거 **FAIL 유지**.

추가 [alias-scope-001](evidence/alias-scope-001/summary.md): 인증된 Wrangler 읽기 전용 CLI로 **Production 3건·Preview 0건·프로젝트 도메인 1개** 실증, Preview 분기 별칭 및 사용자 지정 도메인 경로 부재 **`PASS_SCOPE_ONLY`**. 현재 production UUID/source 불변과 연결. 기존 `aliases:null` 필드 자체는 **미확정**이므로 삭제 전 사전 게이트 **BLOCKED** 유지, 실제 과거 URL 삭제·purge NOT_RUN.

2026-12-01 [history-removal-002](evidence/history-removal-002/summary.md): **읽기 전용 과거 URL 제거 게이트 FAIL**. `cloud_pages_probe.py --expect-history-removed`로 현재 canonical 바이트 **6/6 PASS**, 이전 고유 주소 두 곳은 **12/12 HTTP 200·과거 합성 바이트 일치**로 제거 조건 0/12. 최초 001은 `/index.html` 308로 canonical을 오판한 실패 기록을 보존하고 `/` 직접 조회로 수정했다. SP-10 **80 PASS**, SP-04 **28 PASS**. 실제 삭제·purge·타 PoP·안전 원장 연동은 NOT_RUN, 관리자 직접 Pages Write 우회 FAIL 유지.

- **PARTIAL PASS:** 10-A는 실제 GitHub CI와 정확한 HEAD/합성 산출물 SHA 결속, `merge_group`, Django 배포 설정 검사까지 확인했고 10-C는 로컬 안전 rollback과 실제 격리 Cloudflare production rollback까지 통과했다. 실제 provider rollback은 동일 안전 후보끼리만 검증했다.
- **NOT_RUN:** provider 직접 쓰기 권한을 CI 전용 경로로 제한하는 실제 권한 변경, 실제 AWS 배포 rollback, 제품 Django migration/운영 DB schema rollback, 실제 비밀 저장소·Dependabot 업데이트 PR 호환성 검증, 실제 전체 앱 OFF 감지와 durable 모니터 운영, Discord 실제 전달·수신·실패·중복, 실제 제품 E2E.
- **BLOCKED:** SP-09 오프호스트 데이터 복구·실제 안전 원장 분리는 미완료; 해당 항목을 우회해 공개할 수 없다. 최종 P1 공개 게이트는 계속 보류한다.

**운영 결정 정정(2026-12-01):** 앞서 실증한 provider 직접 Pages Write 우회 **FAIL은 기술적 사실로 보존**한다. 다만 2026-11-30 사용자가 명시적으로 합의한 **개인 소유 계정·코디갤러리 전용 운영의 관리자 예외 위험 수용 `ACCEPTED_RISK`**을 적용한다. 정상 배포의 GitHub 필수 CI·승인 경로는 계속 필수이나 **관리자/로컬 Wrangler의 직접 배포 권한 차단은 `NOT_REQUIRED`**로 SP-10 완료의 필수 조건에서 제외한다. 미완료 안전 원장·제품/DB 롤백·클라우드 전체 장애 및 Discord 실제 알림은 그대로 검증한다([D-009](../../docs/DECISIONS.md)).

## signed-rollback-local-003 — 서명 원장·실제 격리 DB·HTTP 공개 통합 (2026-12-01 KST)

- [최종 증거](evidence/signed-rollback-local-003/summary.md): SP-09 서명 연속 원장/체크포인트와 SP-10 공개 포인터 게이트를 연결했다. 기존 차단 URL의 SHA-256 안전 이벤트를 sequence `10→11`로 반영한 즉시 로컬 HTTP `503`, 재포장된 구 링크 차단, 안전 후보 `200` 복구. 일회용 PostgreSQL17 실제 스키마 `2→3→2`에서 비호환 앱 HTTP 중단·이전 코드 rollback 거부·호환 코드 재활성화, 신뢰 하한 아래 유효한 과거 원장 재생 및 체크포인트 변조 차단까지 **26/26 PASS**. 신규 단위 회귀 **7 PASS** 및 SP-09 원장 단위 함께 **22 PASS**.
- 실패한 002 재실증은 초기 `pg_isready`만으로 사용자/DB 준비를 판단한 간헐적 실패로 보존하고, 실제 인증 SQL 성공 대기 후 003 **26/26 PASS**. 비밀·서명 하한은 실험 프로세스의 임시 값, CI 영수증은 합성, PostgreSQL 스키마는 전용 fixture다. 외부 독립 원장·영구 키·진짜 제품 migration·Cloudflare 과거 URL 차단/원격 rollback **NOT_RUN**. SP-10 전체 `IN_PROGRESS`, D-009 현재 위험 수용 정책 유지.

## ops-monitor-durable-004 — SQLite 알림 원장 재시작·동시성 (2026-12-01 KST)

- [실제 독립 프로세스 합성 증거](evidence/ops-monitor-durable-004/summary.md): 기존 단일 프로세스 `AlertLedger`에서 동일 사건의 발송 전 재관찰·독립 인스턴스가 각각 알림을 시도할 수 있는 문제를 확인했다. 별도 [SQLite 원장](durable_alert_journal.py)에서 `BEGIN IMMEDIATE`로 원자적 선점하고 30초 임대 만료·stale ACK 거부·전달 성공 1시간 억제·실패 시 재시도·해결 후 재발을 기록한다. 독립 프로세스 10회에서 **9/9 PASS**, 감사 이력 **13건**. 동시 실행기 8개 중 1개만 선점, 관련 **7 PASS**, SP-10 전체 **145 PASS**(실행 시점).
- 파일은 동일 호스트의 임시 SQLite이며 외부 알림의 정확히 한 번 전달, 불변/독립 스토리지, 실제 외부 스케줄러, 클라우드 전체 앱 OFF, Discord 실제 발송·수신 **NOT_RUN**. 10-D 로컬 상태 지속 가능성만 **부분 PASS**, SP-10 전체 `IN_PROGRESS`.
- [경계 보강 005](evidence/ops-monitor-durable-005/summary.md): 임대 만료 뒤 다른 실행기의 재선점 전에도 늦은 ACK를 거부하도록 수정하고 별도 프로세스 리허설에 경계 재현을 추가했다. **독립 프로세스 11회·10/10 PASS**, 새 감지/서명 관련 회귀 **14 PASS**. 기존 004 결과는 이력으로 보존한다.

## ops-external-durable-002 — 외부 HTTPS 반복 감지·SQLite 재시작 (2026-12-01 KST)

- [원격 요청·모의 알림 원시 증거](evidence/ops-external-durable-002/summary.md): 별도 Python 프로세스 **8개**, SP-10 기존 합성 Pages HTTPS **11회** 읽기 전용 조회(현재 200/정확 SHA, 없는 alias 404), 100ms 설정 반복 점검 시작 간격 실제 **234.216ms** 관찰. 기대 digest를 합성 변경해 장애·복구·재발을 만들고 SQLite 원장의 중복 억제·재시작·모의 ACK **12/12 PASS**, 감사 **16건**, 관련 회귀 **15 PASS**.
- 기존 클라우드 앱을 실제 종료하지 않았으며 `body_mismatch`는 **합성 기대 digest 오류**이고 `delivery_succeeded`는 실제 Discord 메시지가 아닌 **로컬 모의 ACK**다. 실제 전체 클라우드 OFF, Discord 전달/수신/실패, 상시 외부 스케줄러, 오프호스트 원장 **NOT_RUN**. 10-D 실제 외부 감지 경로 **부분 PASS**, SP-10 전체 `IN_PROGRESS`, D-009 관리자 위험 수용 `ACCEPTED_RISK` 및 공급자 직접 우회 `FAIL`은 유지.

## ops-github-runner-local-001 — 독립 Ubuntu 감지 실행 준비 (2026-12-01)

- [로컬 HTTP 원시 증거](evidence/ops-github-runner-local-001/summary.md): 실제 기존 Pages canonical HTTPS **3/3 HTTP 200·정확 SHA**, 서로 다른 Python 프로세스 2개, 원시 SQLite 감사 기록 0건(정상 요청에서는 알림 불필요), 스모크 **5/5 PASS**, 관련 회귀 21 PASS. Ubuntu 별도 Runner의 [읽기 전용 수동 workflow](../../.github/workflows/sp10-external-monitor-readonly.yml)를 신규 작성해 원격 오류 시에도 artifact 보존하도록 준비했다.
- 이것은 외부 감지 경로의 가용성·무결성 부분 실증이다. 실제 GitHub Runner 실행(병합 이전), 독립 상시 스케줄러, 운영 전체 앱 OFF, Discord 실제 발송/수신·영구 외부 원장은 **NOT_RUN**. 기존 D-009의 관리자 직접 쓰기 위험 수용과 우회 **FAIL**은 유지한다.

## ops-github-runner-remote-001 — 독립 Ubuntu 원격 HTTP 읽기 검증 (2026-12-01)

- [GitHub Actions #46585884442](https://github.com/kjs83036/codygallery/actions/runs/46585884442)는 `main` `d69dffe`에서 두 Python 프로세스의 원격 합성 Pages canonical **3/3 HTTP 200·정확 SHA**를 확인해 **5/5 PASS**, 작업 `completed/success`. [원시 결과·요약](evidence/ops-github-runner-remote-001/summary.md)에 Linux Runner 감사 내역 **0건**(정상 상태)과 요청 CSV를 보존했다.
- 독립 실행기 실행 가능성은 **부분 PASS**. 실제 전체 앱 강제 OFF·복귀, Discord 알림 발송/수신·중복/실패, 지속 외부 스케줄과 오프호스트 SQLite 지속성은 **NOT_RUN**. SP-10 전체 `IN_PROGRESS`, D-009의 `ACCEPTED_RISK`/`NOT_REQUIRED`와 기존 공급자 우회 기술적 `FAIL` 유지.

## ops-scheduled-runner-001 — 독립 Ubuntu 반복 감지 예약 구성 (2026-12-01)

- 기존 [읽기 전용 외부 모니터 워크플로](../../.github/workflows/sp10-external-monitor-readonly.yml)에 GitHub Actions `schedule`을 추가했다. 매시 **7분·37분**의 GitHub 예약 실행과 기존 `workflow_dispatch`를 병행하며, 보호 `main` 전용·`contents: read`·배포/Discord 쓰기 권한 없음·실패 시 원시 artifact 보관을 유지한다.
- 로컬 [워크플로 계약·실행기 회귀](tests/test_external_runner_smoke.py) **6/6 PASS**, 관련 [정책 회귀](tests/test_decision_consistency.py) 및 [필수 CI 계약](tests/test_ci_workflow_policy.py) **12/12 PASS**, SP-10 전체 **159/159 PASS**(Django·psycopg가 있는 기존 가상환경). 최초 다른 가상환경의 의존성 누락으로 발생한 5개 실패는 올바른 의존성 환경에서 재검증했다. [독립 프로세스 사전 HTTP 증거](evidence/ops-scheduled-runner-001/summary.md)는 실제 HTTPS **3/3**, 검사 **5/5 PASS**다. 예약 이벤트가 실제 GitHub Runner를 시작했는지는 실행 기록으로 별도 판정한다.
- [PR #29](https://github.com/kjs83036/codygallery/pull/29) 병합 `eb0efd3`, PR·main 필수 CI 두 작업 SUCCESS. 병합된 `main`의 [실제 Ubuntu 수동 실행 #46595542398](https://github.com/kjs83036/codygallery/actions/runs/46595542398)은 합성 HTTPS **3/3·5/5 PASS**, 서로 다른 Linux 프로세스 2개 및 원시 artifact 보존 PASS([증거](evidence/ops-scheduled-runner-001/summary.md)).
- 이 설정은 합성 Pages URL 한 곳을 반복 조회하는 **예약 감지**다. GitHub 예약 실행의 지연/누락, 실행 간 SQLite 감사 이력 초기화, 외부 알림 전송 부재로 **연속 감시·중복 억제·장애 즉시 알림 SLA는 미충족**이다. 클라우드 앱 전체 OFF·복구 및 Discord 실제 전달·수신·중복은 **NOT_RUN**, SP-10 전체 `IN_PROGRESS` 유지.

## discord-contract-001 — Discord 전송·ACK·429 재시도 SQLite 결합 (2026-12-01)

- [계약과 검증 기록](evidence/discord-contract-001/summary.md): 메시지는 공식 Discord HTTPS webhook의 `wait=true` 응답에서 **200+유효 메시지 ID**를 받았을 때만 `delivery_succeeded`로 기록한다. 설정/전송기 부재, redirect, 204/429/5xx, 응답 변조 및 예외에서 성공 ACK를 거부한다. `Retry-After`가 기존 60초보다 긴 경우 SQLite 재시도 시각을 연장하며 만료된 선점 ACK도 거부한다.
- 로컬 모의 HTTP/가짜 transport와 SQLite에서 신규 **48 PASS**, SP-10 전체 **207/207 PASS**. 실제 Discord 채널 전송·수신·실제 클라우드 OFF 및 예약 실행기와의 통합 **NOT_RUN**; 이 검증만으로 10-D 운영 완료 판정을 하지 않는다. SP-10 `IN_PROGRESS`, D-009 관리자 예외 `ACCEPTED_RISK` 유지.

## ops-monitor-manual-002 — 독립 Ubuntu HTTPS 모니터 재실행

- [GitHub #46602663382](https://github.com/kjs83036/codygallery/actions/runs/46602663382)은 `main 7cc401f`, `workflow_dispatch`, 성공. [원시 원격 증거](evidence/ops-monitor-manual-002/summary.md)에서 별도 Linux 프로세스 **2개·HTTPS 3/3·조건 5/5 PASS**, 정상 상태 감사 0건. 실제 `schedule` 이벤트는 아직 **NOT_OBSERVED**이며 연속 감지·외부 SQLite 영속성·실제 Discord/전체 앱 OFF는 NOT_RUN. 관리자 Pages Write `ACCEPTED_RISK` 유지.

## discord-auto-local-001 — GitHub 예약 합성 Pages 조건부 알림 준비 (2026-12-01)

- [GitHub 예약 워크플로](../../.github/workflows/sp10-discord-monitor-auto.yml)와 [실행기](run_discord_auto_monitor.py): 기존 GitHub Secret만 Discord 전송기에 주입한다. 공개 합성 canonical의 고정 digest를 두 번 연속 검사한 뒤 장애·복구 상태가 확정될 때만 발송하며, GitHub Actions cache에 저장한 SQLite 원장을 다음 예약 실행에서 복원하고 같은 workflow를 직렬화한다. cache는 축출·누락될 수 있어 실행 간 정확히 한 번 전송을 보장하지 않는다.
- 로컬 **신규 10 PASS**, 관련 Discord 회귀 **69 PASS**, SP-10 전체 **231 PASS**. GitHub 예약 이벤트 실제 발화, 원격 cache 상태 복원, 실제 장애 후 자동 전송은 이 시점 **NOT_RUN**이며 10-D 부분 구현, 전체 SP-10 **IN_PROGRESS**다. 유료 클라우드 리소스·구독을 만들지 않는다.

## discord-auto-github-001 — GitHub 원격 연속 2회 정상 감시·상태 캐시 복원 (2026-12-01)

- [원격 증거](evidence/discord-auto-github-001/summary.md): [수동 실행 #46649310692](https://github.com/kjs83036/codygallery/actions/runs/46649310692)와 [#46649396856](https://github.com/kjs83036/codygallery/actions/runs/46649396856) 모두 completed/success. 합성 Pages HTTPS **정확 상태 4/4 HTTP 200**, Discord **불필요한 전송 0건**, 각 실행의 공개 JSON artifact를 실제 다운로드해 확인했다.
- 두 번째 실행에서 이전 첫 실행의 SQLite 캐시 복원 키 및 새로운 캐시 저장 키를 원격 GitHub Actions 로그로 확인했다. **실행 간 상태 전달 PASS**, 캐시의 영구 지속성·실제 장애 발생 시 자동 전송은 별개다. 신규 예약 schedule 이벤트 **NOT_OBSERVED**, 실제 앱 전체 OFF/복구·실패 도메인 독립 원장 **NOT_RUN**. SP-10 전체 **IN_PROGRESS**와 D-009 위험 수용 및 과거 제거 FAIL 유지.

## ops-host-scheduled-006 — Windows 30분 예약 자동 실행·영속 원장 (2026-12-01 KST)

- [실측 예약 실행 및 안전 증거](evidence/ops-host-scheduled-006/summary.md): 현재 사용자의 Windows 작업 스케줄러 `Codygallery-SP10-ReadOnly-Monitor`를 실제 등록했다. CLI 2회·작업 수동 시작 1회 후 **17:20:20 KST 실제 예약 자동 발화 1회**를 확인했다(`LastTaskResult=0`, 누락 0). 네 번 모두 외부 Pages HTTPS 200·정확 SHA, 로컬 SQLite 원장 이력 `1→2→3→4` 지속 **PASS**. 관련 알림/외부 원장 회귀 **18 PASS**.
- 읽기 전용 모니터는 클라우드 앱과 별도 Windows 호스트이지만 해당 PC의 전원과 사용자 세션에 의존한다. 실제 장애가 없어 Discord 메시지 전송과 재시도는 실행하지 않았다. `delivery_succeeded`를 허위 기록하지 않는 로직만 검증했다. GitHub Actions 최신 100개에 `schedule` 이벤트 **0**(수동 실행 3개), 외부 독립 SQLite·실제 Discord 테스트 채널·격리 클라우드 앱 전체 OFF·제품 E2E는 **NOT_RUN/NOT_OBSERVED**. 전체 SP-10 **IN_PROGRESS**, D-009 관리자 예외 정책 및 과거 제거 FAIL 유지.

## discord-live-002 — 등록된 웹훅으로 실제 Discord 가상 장애·복구 2회 전송 (2026-12-01)

- **사용자 화면 확인 추가(2026-12-01):** 테스트 전용 Discord 채널에 가상 장애·가상 복구 메시지 **2건 모두 표시됨**을 사용자가 확인했다(USER_CONFIRMED_2/2). 기존 원격 API ACK 결과와 구별하며 독립 화면 캡처나 예약 자동 알림 증거는 아니다.
- [실제 원격 테스트](evidence/discord-live-002/summary.md): 사용자가 등록한 GitHub Actions Secret `DISCORD_WEBHOOK_URL`을 `main`의 `workflow_dispatch` 전용 읽기 권한 워크플로에 연결했다. [#46643121873](https://github.com/kjs83036/codygallery/actions/runs/46643121873), `main 0fdba99e`, `completed/success`. 다운로드한 원격 아티팩트에서 가상 장애 **HTTP 200+메시지 ID ACK**, 가상 복구 **HTTP 200+메시지 ID ACK**, 두 사건의 SQLite 재연결 중복 억제 **PASS** 확인. 해당 채널에 대한 비밀 URL/ID를 로그·아티팩트에 노출하지 않는다. 로컬 SP-10 **221 PASS**, PR #36 필수 CI 두 작업 성공.
- 실제 서버 장애 유발·클라우드 전체 OFF·예약 모니터의 자동 Discord 통지·서로 다른 GitHub run 사이의 영속 원장·채널 UI 육안 확인은 **NOT_RUN**. 강제 Discord 429/5xx는 기존 모의 transport 회귀만 통과했으며 실제 외부 rate limit을 유발하지 않았다. **10-D 부분 PASS / SP-10 전체 IN_PROGRESS**. D-002의 절대 무과금 조건에 따라 R2 유료 구독 활성화는 금지한다. D-009 관리자 Pages Write 위험 수용과 과거 우회 FAIL 기록을 유지한다.

## isolated-discord-live-001 — 격리 실제 HTTP 장애 자동 Discord ACK (2026-12-01)

- [원격 원시 증거](evidence/isolated-discord-live-001/summary.md): [PR #40](https://github.com/kjs83036/codygallery/pull/40) 필수 CI 두 작업 성공·main 병합, GitHub Actions [#46664877307](https://github.com/kjs83036/codygallery/actions/runs/46664877307) 실제 실행 SUCCESS. Runner 내부 HTTP 상태를 정상 200/200→장애 503/503→지속 503/503→복구 200/200→안정 200/200으로 전환하여 **5/5 PASS**. Discord **장애·복구 각각 HTTP 200 ACK**, 같은 장애 중복 발송 억제, 정상 발송 0; 로컬 관련 **61 PASS**.
- 실제 Discord 채널 UI 확인은 별도이며 신규 메시지 **NOT_RUN**. GitHub `workflow_dispatch` 실증이므로 `schedule` 이벤트는 **NOT_OBSERVED**, 실제 Cloudflare/AWS 전체 OFF·실제품 장애·호스트 간 영구 상태·키 관리 **NOT_RUN**. 상태 `IN_PROGRESS` 유지.

## signed-rollback-local-004 — 격리 안전 원장·스키마 롤백 재검증 (2026-12-01)

- [신규 원시 증거](evidence/signed-rollback-local-004/summary.md): 일회용 PostgreSQL17·로컬 HTTP·서명 원장 및 스키마 2↔3 통합 회귀 **26/26 PASS**, 컨테이너 삭제 확인. 실제 운영 DB·Cloudflare 고유 URL의 롤백·영구 원장 **NOT_RUN**. 기존 [003](evidence/signed-rollback-local-003/summary.md)의 실험 결과를 대체하지 않고 독립 재현으로 보존한다.

## discord-auto-state-guard-001 — GitHub 캐시 원장 유실 안전 차단 (2026-12-01~02 KST)

- [원격 원시 증거](evidence/discord-auto-state-guard-001/summary.md): [PR #44](https://github.com/kjs83036/codygallery/pull/44) CI 통과·main 병합. GitHub cache에 이전 유효 SQLite가 없거나 손상되면 새 원장을 자동 생성하지 않고 **점검·Discord 발송 전에 중단**한다. [원격 수동 #46671118809](https://github.com/kjs83036/codygallery/actions/runs/46671118809)에서 이전 원장 복원 및 무결성 확인, 합성 HTTPS 200/200·불필요한 전송 0·다음 캐시 저장 **PASS**, 로컬 관련 17 PASS. cache 자체가 지워지면 자동 복구되지 않으며 GitHub `schedule` 실제 발화는 **NOT_OBSERVED**.

## host-dispatch-001 — Windows 예약 백업 GitHub 감시 실제 자동 발화 (2026-12-02 KST)

- [원시·스케줄러 증거](evidence/host-dispatch-001/summary.md): [PR #48](https://github.com/kjs83036/codygallery/pull/48) CI 성공·main 병합. 기존 Windows 30분 읽기 전용 감시는 보존하고 새 `Codygallery-SP10-GitHub-Discord-Dispatch` 작업을 현 사용자로 등록. `Start-ScheduledTask` 직접 발화·[GitHub #46674790073](https://github.com/kjs83036/codygallery/actions/runs/46674790073) success 및 **00:05:05 KST 실제 자동 예약 실행**·[GitHub #46674937225](https://github.com/kjs83036/codygallery/actions/runs/46674937225) success, 양쪽 cache 유효·HTTPS 200/200·Discord 미전송 확인. Windows 두 실행의 LastTaskResult 0·작업 누락 0. webhook Secret은 GitHub에만 저장, 로컬 PC는 gh 키링으로 GitHub `workflow_dispatch` 이벤트만 호출한다.
- **한계:** GitHub 자체 이벤트 `schedule`은 여전히 **NOT_OBSERVED**. Windows 전원·계정/키링·네트워크 필요, 실제 Cloudflare/AWS 제품 전체 장애·자동 Discord 실장애 알림과 독립 영구 오프호스트 원장은 **NOT_RUN**. SP-10 전체 `IN_PROGRESS`; D-002 절대 0원, D-009 관리자 위험 수용 유지.

## host-dispatch-002 — 두 번째 Windows 예약 자동 감시 GitHub 실행 (2026-12-02 KST)

- [Windows 및 GitHub 검증](evidence/host-dispatch-002/summary.md): **00:35:35 KST** Windows 예약 작업 `LastTaskResult=0`, 누락 0건; 실제 [GitHub #46680905294](https://github.com/kjs83036/codygallery/actions/runs/46680905294)는 같은 `main 44f887e`의 `workflow_dispatch` / completed/success. 공개 artifact를 내려받아 캐시 유효·HTTPS **200/200**·`healthy`·Discord 미발송을 확인했다.
- 두 GitHub 감시 워크플로의 `active` 상태와 기본 브랜치 `main`도 원격 조회했다. 실제 GitHub 자체 `schedule` 이벤트는 **NOT_OBSERVED**, Windows 백업 발화와 구분한다. 제품 장애·독립 오프호스트 원장·자동 Discord 실장애 송신 및 영구 상태는 **NOT_RUN**. 10-D 부분 PASS, SP-10 전체 **IN_PROGRESS**.

## dev-host-boundary-20261202 — 개발 PC 운영 의존성 철거 및 재발 방지 (2026-12-02 KST)

- [실행·검증 기록](evidence/dev-host-boundary-20261202/summary.md): 사용자 확정 [D-011](../../docs/DECISIONS.md)에 따라 두 Windows 30분 상시 예약을 등록 해제하고 각각 **미등록 재조회 PASS**. 기존 설치 스크립트는 `-Remove` 전용으로 변경했다. 과거 자동 발화·정상 HTTPS/GitHub 실행 증거는 역사적 사실로 보존하되 **운영 후보에서 제외(SUPERSEDED)**한다.
- [SP-10 필수 CI 계약](tests/test_development_host_boundary.py)은 개발 PC의 신규 PowerShell 예약 등록 경로를 차단하고 SP-09의 실행 후 정리되는 일회용 합성 작업만 예외로 둔다. GitHub `schedule` 실제 발화, 독립 오프호스트 영속 상태와 실제 제품 장애→Discord 자동 통보는 **NOT_OBSERVED/NOT_RUN**. SP-10 전체 **IN_PROGRESS** 및 비용 0·기존 사용자 결정 유지.

## github-schedule-rearm-20261202 — GitHub 자체 예약식 재등록·원격 수동 교차 검증

- [원격·설정 증거](evidence/github-schedule-rearm-20261202/summary.md): 기본 브랜치 `main`·공개 저장소·Actions `enabled`·두 워크플로 `active`임에도 GitHub REST `event=schedule` **0회** 확인. GitHub Runner 수동 [#46778499956](https://github.com/kjs83036/codygallery/actions/runs/46778499956), [#46778504524](https://github.com/kjs83036/codygallery/actions/runs/46778504524)는 모두 성공; Discord 감시의 실제 이전 캐시 복원·건강 판정·전송 0건 확인.
- GitHub 공식 예약 재등록·피크 회피 시도로 읽기 전용 `27,57`, Discord `29,59`(UTC) **30분 간격 유지**. GitHub에서 자동 발화·실제 장애/복구 알림은 **별도 관측 전까지 NOT_OBSERVED/NOT_RUN**. 개발 PC 예약·클라우드 배포·유료 계정 변경 없음.

## cron-free-local-20261202 — Cloudflare Free 격리 Cron 후보·비용 게이트 (2026-12-02)

- [실행·설계 증거](evidence/cron-free-local-20261202/summary.md): [D-012](../../docs/DECISIONS.md)의 별도 Cloudflare Workers Cron + SQLite DO 합성 감시 후보. 고정 Pages HTTPS 2회·정확 SHA, 2초 간격, 비공개 원장·공식 Discord ACK 후 기록, ACK 미확정 시 중복 재발송 차단. Node 기본 테스트 **15 PASS**, Wrangler 4.170.0 `deploy --dry-run` SQLite DO 바인딩·번들 **PASS**, 로컬 `__scheduled` **200**·외부 `/` **404**. 외부 Cron/계정 자원·실제 Discord·실서비스는 미변경.
- 실제 Workers Free 요금제/5개 Cron 공유 한도와 Cloudflare Secret 제공 경로를 확인하지 못했으므로 **원격 배포 BLOCKED_ACCOUNT_PLAN_AND_SECRET**. GitHub `schedule` 실제 발화 0회 `NOT_OBSERVED`, 제품 장애 자동 복구/발송·독립 영구 알림 원장 **NOT_RUN**. SP-10 **IN_PROGRESS**, D-002/D-011 유지.

## cloudflare-free-account-20261202 — 실제 Free 계정·Cron·Secret 경로 읽기 검증

- [Cloudflare/GitHub 실제 읽기 결과](evidence/cloudflare-free-account-20261202/summary.md): 로그인 계정 Workers **무료 US$0 현재 요금제**, Worker 1개·기존 Cron **0/5**, Worker 일 100,000회/CPU 10ms·SQLite DO 무료 저장/요청 한도 확인. GitHub 기존 Discord secret·승인형 Cloudflare 환경 secret 존재 확인(비밀값 비조회). **계정 요금제/기존 Cron/Secret 전달 방식 미확정 차단은 해제**, 클라우드 런타임 권한·자동 예약/알림 실증은 별도.
- [GitHub 배포 사전 게이트](../../.github/workflows/sp10-cron-free-deploy.yml): 수동 요청 + 성공한 보호 `main` CI + 기존 `sp10-pages-probe` 환경 리뷰 승인 뒤에만 격리 Cron Worker를 배포하고 Runner 내부에서 Discord Secret 주입. 원격 배포 전까지 CPU·실제 DO·예약 발화 **NOT_RUN**, SP-10 전체 `IN_PROGRESS`.

## cron-free-preflight-20261202 — 실제 main CI 및 승인 대기·Pages 자동화 헤더 회귀

- [원격 조회·독립 로컬 근거](evidence/cron-free-preflight-20261202/summary.md): `main 0117ea4` CI [#46785909198](https://github.com/kjs83036/codygallery/actions/runs/46785909198) 성공, Cron 승인형 [#46786094926](https://github.com/kjs83036/codygallery/actions/runs/46786094926) `preflight` 성공·`deploy` GitHub Environment **승인 대기**. 실제 Cloudflare 배포/예약 발화는 **NOT_RUN**.
- 합성 Pages Python 기본 User-Agent에서 403, 명시적 User-Agent에서 200·정확한 SHA 일치를 확인해 후속 수정 브랜치에 고정 헤더와 회귀를 추가했다. Node **16/16 PASS**; 이 브랜치의 CI·원격 Cron 테스트는 **NOT_RUN**. 기존 10-D와 SP-10 전체는 `IN_PROGRESS`.

## cron-free-deploy-fail-20261202 — 첫 환경 승인 후 Wrangler 배포 실패

- [원시 GitHub 실행·로컬 조회](evidence/cron-free-deploy-fail-20261202/summary.md): `main 0117ea4`의 승인형 [#46786094926](https://github.com/kjs83036/codygallery/actions/runs/46786094926)은 사전 CI/정책 검사·사용자 Environment 승인·배포 직전 HEAD/Secret 검사는 **PASS**, `cloudflare/wrangler-action@v4`에서 **FAIL**. 기존 `quiet: true` 때문에 Cloudflare 원인은 미확정이다.
- 같은 Wrangler 4.170.0 **로컬 dry-run PASS**, 연결된 Cloudflare 계정의 Worker 조회 `10007`(미존재). 다음 CI 배포에서 GET 전용 Cloudflare Workers Scripts 권한 사전 검사와 일반 Wrangler 오류 출력을 보강했다. 신규 Python `unittest` **3 PASS**, Cron Node **16 PASS**. 실제 원격 재배포·예약/CPU·DO 상태·자동 Discord ACK는 **NOT_RUN**. 전체 `IN_PROGRESS`.

## cron-token-scope-20261202 — Pages 전용 API 토큰의 Workers 권한 부족

- [Cloudflare 계정 토큰 UI 읽기 증거](evidence/cron-token-scope-20261202/summary.md): 최초 실패한 GitHub 배포에서 사용한 기존 토큰은 **Pages Write만 보유**하며 Workers Scripts 권한이 없다. 같은 시각 토큰 마지막 사용·Worker 미존재 확인. 기존 Pages CI Secret은 그대로 유지하고 Cron 워크플로에 전용 `SP10_CLOUDFLARE_WORKERS_API_TOKEN` 참조를 분리한다.
- 실제 신규 Worker 생성에는 Cloudflare Workers 제품 Admin 범위가 필요하다는 [공식 역할 문서](https://developers.cloudflare.com/workers/authorization/workers/) 확인. 전용 토큰 생성·GitHub Environment Secret 등록은 **BLOCKED_USER_AUTHORIZATION**, 그 전 새 원격 배포 `NOT_RUN`. 추가 계정·과금·PC 예약은 필요 없다. SP-10 `IN_PROGRESS` 유지.

## cron-free-remote-deploy-20261202 — 승인형 독립 무료 합성 Worker 실제 배포

- [원격 GitHub·Cloudflare·읽기 전용 CLI·계정 UI 증거](evidence/cron-free-remote-deploy-20261202/summary.md): 사용자의 별도 Cloudflare Workers 토큰 등록·기존 GitHub Environment 재승인 후 [#46790679341](https://github.com/kjs83036/codygallery/actions/runs/46790679341)에서 CI 사전 검증·배포 **두 job PASS**, 보호 `main f2d6cd0`·[CI #46788931397](https://github.com/kjs83036/codygallery/actions/runs/46788931397) 결속. 원격 Worker `cg-sp10-synthetic-cron-probe` 버전 `0e29303a`, Cron `17,47 * * * *` **1개**, DO `ALERT_STATE` 바인딩 **1개**, Secret `DISCORD_WEBHOOK_URL` **이름만 확인**, 공개 URL 0. 합성 원본 HTTPS 2회 HTTP 200·235 bytes·고정 SHA 일치 **PASS_REMOTE_DEPLOY_ONLY**.
- 관측 시점 Cloudflare Worker 호출 0·CPU 0ms·오류 0. **자동 예약 2회 이상 실발화 NOT_OBSERVED**, 실제 DO 저장/재발화·CPU 한도·Discord 장애/복구 ACK·pending 복구 **NOT_RUN**. 기존 GitHub `schedule` 미관측과 최초 Pages 전용 토큰 배포 실패는 이력으로 유지, 전체 SP-10 **IN_PROGRESS**.

## cron-free-automatic-20261202 — 무료 Cron 원격 실행·DO 저장 접근 실측 및 pending 검토 후보

- [동일 원격 버전의 읽기 전용 실측](evidence/cron-free-automatic-20261202/summary.md): 12:28 KST Cloudflare Worker 최근 24시간 **3회 호출**, 전용 합성 Pages HTTPS **2xx 6회**, 하위 요청 9회, Worker 오류 0·CPU 표시 2ms. 연결된 DO `AlarmState`는 HTTP **3회 성공/0 오류**, 저장소 **읽기 2·쓰기 3**, 약 12.29kB. `PASS_CRON_INVOCATIONS_3`·`PASS_REMOTE_DO_IO`; 최초 배포 당시 `NOT_OBSERVED`는 이력으로 보존한다.
- 비공개 DO RPC의 `pending` 운영자 검토 후보를 로컬 구현하고 신규 3개 회귀를 추가했다. **Node 19/19**, Free 설정 검사 PASS·Wrangler 4.170.0 **dry-run PASS**. 현재 원격 버전에는 미배포이며, 실제 DO 원장 내용·운영자 인증 호출 경로·합성 장애/복구 Discord ACK·중복·영구 외부 감사 원장은 **NOT_RUN**. GitHub 자체 `schedule` 여전히 **NOT_OBSERVED**. 전체 SP-10 **IN_PROGRESS**, D-012 **PROPOSED**.

## monitor-admin-local-20261205 — 10-D 비공개 관리 호출·SQLite 재기동

- [로컬 검증 증거](evidence/monitor-admin-local-20261205/summary.md): 기존 pending 검토 보존, 별도 Secret 인증 named RPC·마스킹된 읽기·전송 중 경합 차단. Node 22 PASS, 로컬 실제 workerd/SQLite DO 통합 1 PASS(재기동 2회·합성 scheduled 3회·중복/미확정/인증/경합), Python 정책 24 PASS, Free 구성 검사 및 Wrangler dry-run PASS. 기존 CI 승인·비공개 Worker 설정 유지.
- 새 원격 배포·실제 관리 Secret 등록/호출자·DO 값 조회/재기동·Cron 자동 장애/복구 Discord ACK 및 운영 채택 NOT_RUN/BLOCKED_USER_AUTHORIZATION. SP-10 IN_PROGRESS, D-012 PROPOSED. 10-C는 이번 작업에서 미착수.

## local-close-10c-20261205 — 10-C/10-D 추가 로컬 검증

- [증거 및 외부 선행조건](evidence/local-close-10c-20261205/summary.md): 10-C 활성 포인터 스키마 범위 및 DB 신원 결속 보완, Python 50 PASS·일회용 PG17/HTTP 30/30 PASS. 10-D 원장 시각/상태 불일치 거부, Node 23 PASS·workerd/SQLite 통합 1 PASS. 원격 변경 없음.
- 10-C는 SP-09 독립 신뢰 하한/키 및 실제 DB·CDN 게이트가 선행한다. 10-D는 별도 승인된 격리 호출자/Secret/CI 및 원격 Cron·Discord 시험이 필요하며 SP-09와 독립이다. 실제 호출자 인증 계약 확정 후 로컬 결선 검증 필요. SP-10 IN_PROGRESS 유지.

## identity-preflight-local-20261205 — 10-D 신원 결속·보호 배포 사전 검사

- [증거](evidence/identity-preflight-local-20261205/summary.md): 검증기 미설정 기본 차단, 검증된 subject의 reviewer 결속 및 위조 입력 거부. Node 24·workerd 통합 1·Python 41 PASS. 기존 보호 main/Environment 정책 무변경, 테스트 브랜치 CI도 배포 거부. 실제 인증 수단·원격 무료/권한/정리 확인 및 원격 검증 NOT_RUN. SP-10 IN_PROGRESS.

## isolated-route-local-20261206 — 10-D 격리 push 경로

- [로컬 증거](evidence/isolated-route-local-20261206/summary.md): 정확한 테스트 브랜치 무비밀 push preflight 및 비활성 보호 Environment 작업 템플릿. Python 77·Node 24 PASS, CLI/YAML PASS. 기존 main 보호 무변경. 실제 인증/승인/자격증명/Free/정리 검증기 부재로 배포 BLOCKED, 원격 NOT_RUN. SP-10 IN_PROGRESS.

## isolated-solo-policy-20261206 — 10-D 격리 1인 승인 예외

- [증거](evidence/isolated-solo-policy-20261206/summary.md): 격리 환경 자기 승인 허용만 반영, 지정 수동 승인자·관리자 우회 금지·정확한 브랜치·Secrets 0 실제 GET 확인. 승인 기록/SHA 결속 및 실제 호출자 인증 차단 유지. Python 89 PASS. 기존 OAuth는 광범위 권한으로 격리 자격증명 불인정, Free/채널 미확인. 원격 preflight #47540136175 success(기준 035420a), 실제 배포 NOT_RUN.

## reuse-readiness-20261206 — 기존 합성 Worker 재사용 준비

- [증거 및 승인 체크리스트](evidence/reuse-readiness-20261206/summary.md): 기존 배포 `0e29303a`/원본 `f2d6cd0`, 자연 Cron/DO 실측, 사용자/닷 격리·채널 확인 대조. 승인 검증기 실제 미승인 거부는 사용자 제공 증거. 원본에 관리 RPC 없음, 개별 Worker Editor 범위 미증명, 전체 Free 잔량·안전 롤백·실제 호출자 결선 미완료. Python 126 PASS. 기존 자원 유지 우선, 실제 변경은 별도 한정 승인 전 BLOCKED.
