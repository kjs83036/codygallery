# SP-10 — 합성 CI·불변 배포 후보·롤백 안전성 검증

- 기준: [기술 검증 10-A~D](../../docs/TECHNICAL_VALIDATION.md), [P0 축소 실행계획](../../docs/P0_EXECUTION_PLAN.md), [SP-03 발행](../sp-03/RESULT.md), [SP-04 안전 차단](../sp-04/RESULT.md), [SP-09 복구](../sp-09/RESULT.md).
- **IN_PROGRESS**: P0 합성 릴리스 게이트, 실제 GitHub Actions 후보 생성, 폐기 가능한 전용 Cloudflare Pages 프로젝트의 동일 안전 후보 production 배포·rollback까지 검증했다. 실제 제품/AWS 배포, 운영 Discord/Neon 데이터·키·비밀값, 실제 DB migration은 포함하지 않는다.

## 실험 구현

- [release_gate.py](release_gate.py): 필수 CI 검사 3개(unit, security, safety) 중 실패·건너뜀·미실행이 있으면 후보 활성화 차단. 신뢰된 Git HEAD와 CI 영수증의 SHA-40, 산출물 SHA-256 및 파일 바이트 일치, 스키마 버전 범위·안전 sequence·차단 URL을 점검한다. 이전 활성본이 있으면 격리 폴더의 불변 아티팩트를 재확인한 뒤 **활성 포인터 한 파일만 원자 교체**한다. 이 구현은 **CI 영수증의 공급자 서명·진위를 자체 검증하지 않고 호출자가 검증해 제공했다는 전제**이므로 운영 배포 게이트가 아니다.
- [run_rehearsal.py](run_rehearsal.py): 127.0.0.1 임시 HTTP 서버에서 새 아티팩트의 페이지·카탈로그·직접 과거 경로 접근을 smoke test하고, 차단 상태가 갱신되면 최신 버전이 올 때까지 503으로 유지한다. 실패/건너뛴 CI·잘못된 HEAD·오래된 안전 상태·비호환 스키마·점검 모드를 검증한다. **CI 영수증은 합성 값**, 차단 상태도 해당 프로세스 메모리로서 실제 영구 원장이나 CDN 통제가 아니다.
- [GitHub 합성 CI](../../.github/workflows/sp10-synthetic-ci.yml): 리포지토리 읽기 전용 권한으로 Django `check --deploy`와 SP-03/04/09/10 합성 회귀를 실행하며, **필수 테스트가 성공한 경우에만** [ci_candidate.py](ci_candidate.py)가 체크아웃 SHA에 결속한 합성 HTML/JSON/manifest를 만든다. `pull_request`와 `merge_group`에서 동일 check를 만들 수 있게 했다. 워크플로 자체에는 Cloudflare/AWS deploy 명령이 없다.
- [승인형 Pages 배포와 관리자 예외](CI_PAGES_ACCESS.md): GitHub `sp10-pages-probe` Environment·보호 브랜치·승인 규칙 및 Cloudflare 토큰/Secret 등록 후 실제 합성 CI 배포까지 검증했다. 소유자 로컬 Wrangler 직접 배포는 [D-009](../../docs/DECISIONS.md)의 `ACCEPTED_RISK`이며 강제 차단은 `NOT_REQUIRED`다.
- [Cloudflare probe](cloud_pages_probe.py): `codygallery-sp10-*` 전용 프로젝트와 8자리 고유 deployment id만 허용하고, canonical/고유 URL의 실제 바이트를 로컬 검증 후보와 반복 대조한다. [cloud-release-001](evidence/cloud-release-001/summary.md)에서 실제 production rollback 후 30/30 PASS했다.
- [과거 URL 제거 게이트](evidence/history-removal-002/summary.md): `cloud_pages_probe.py --expect-history-removed`는 canonical의 정확 바이트를 확인하면서 과거 고유 주소의 404/410만 제거 성공으로 인정한다. 2026-12-01 읽기 전용 재측정은 canonical 6/6 정상·과거 12/12 접근 지속으로 **제거 FAIL**이다. 원격 삭제·타 PoP·안전 원장 검증은 별도다.
- [공급자 삭제 전 신원 확인](evidence/provider-preflight-001/summary.md): `provider_removal_preflight.py`가 기존 production 3개·정확한 활성 배포 ID·구 배포 alias를 검증한다. 실제 Wrangler CLI 목록 재검증은 PASS지만 canonical ID 및 alias를 별도 공급자 API로 확인할 때까지 **BLOCKED**. `cloudflare_provider_snapshot.py`와 [승인형 GET 전용 워크플로](../../.github/workflows/sp10-provider-readonly-preflight.yml)가 후속 경로이며 배포/삭제 명령은 없다.
- [공급자 이중 조회·별칭 확인](evidence/provider-preflight-003/summary.md): 실제 `aliases:null`은 별칭 부재 미확정이므로 차단. 공급자 REST GET을 연속 두 차례 실행해 시점 간 대상·alias 변경을 거부하는 조회 전용 사전 게이트를 추가했다. 두 조회 일치도 삭제 승인/원자적 경쟁 방지를 뜻하지 않는다.
- [운영 감지 후보](ops_monitor.py): canonical 또는 같은 SP-10 프로젝트의 8자리 deployment host만 허용하고 HTTPS 200+정확 바이트를 정상으로 판정한다. 합성 사건 원장은 첫 알림, 중복 억제, delivery 실패 backoff/retry, resolve 후 재발을 다룬다. [ops-monitor-003](evidence/ops-monitor-003/summary.md)에서 외부 200/404와 합성 사건 **13/13 PASS**했다.
- [서명 안전 원장 연동](signed_release_adapter.py): SP-09에서 매 요청 확인한 서명 이벤트의 URL SHA-256을 릴리스 HTML/카탈로그의 실제 주소와 대조하고, 일회용 DB의 실제 schema와 안전 sequence까지 확인해 503/200을 판정한다. [10-C 통합 검증](evidence/signed-rollback-local-003/summary.md)은 격리 PostgreSQL17 schema `2→3→2`, 서명 후퇴·변조·구 링크 거부와 안전 rollback **26/26 PASS**. 키·외부 신뢰 하한은 합성 임시값으로 운영용 기능이 아니다.
- [10-D SQLite 알림 상태 지속 실험](durable_alert_journal.py): 기존 메모리 원장의 중복 발송 위험을 독립 검토해 원자적 선점·임대 만료·재시도·기한 지난 ACK 차단·감사 이력을 추가했다. [최종 서로 다른 Python 프로세스 11회 리허설](evidence/ops-monitor-durable-005/summary.md)은 **10/10 PASS**(이전 004는 9/9). 로컬 SQLite만 실증했으며 실제 Discord 발송·클라우드 전체 중단·외부 모니터 스케줄러는 별도다.
- [10-D 외부 HTTPS 영속 감지](run_external_durable_probe.py): 기존 합성 Pages의 실제 200/정확 SHA와 없는 alias 404를 8개 독립 프로세스에서 읽기 전용 조회하며, 합성 digest 장애/복구·SQLite 중복 제어를 [12/12 실증](evidence/ops-external-durable-002/summary.md)했다. `delivery_succeeded`는 모의 ACK이며 실제 Discord 발송·클라우드 전체 OFF는 별도다.
- [10-D 별도 GitHub Runner 읽기 전용 감지](run_external_runner_smoke.py): 고정 Pages 정상 URL/후보 SHA를 2개 별도 Python 프로세스에서 확인·감사 이력을 저장하고 실패를 artifact로 남기는 [수동·30분 예약 workflow](../../.github/workflows/sp10-external-monitor-readonly.yml)를 구성했다. 매시 7분·37분 예약은 GitHub 실행 지연·누락 가능성이 있으며 각 실행의 SQLite 원장은 별도로 생성된다.
- [GitHub 별도 Ubuntu Runner 실제 실행](evidence/ops-github-runner-remote-001/summary.md): [#46585884442](https://github.com/kjs83036/codygallery/actions/runs/46585884442) `completed/success`, 독립 Python 프로세스 2개·실제 합성 Pages HTTPS 3/3 정확 SHA, 검증 **5/5 PASS**. 위 증거는 수동 1회 감지에 해당하며 예약 반복의 실제 실행·실제 Discord 발송과는 구분한다.
- [10-D Discord 전송·ACK 계약](discord_alert.py): 공식 HTTPS webhook 호스트·경로 검증, `wait=true` 메시지 ID 승인, 리다이렉트/실패 거부, 비밀 노출 방지, SQLite 알림 원장에 실패·성공 및 429 `Retry-After`를 결속했다. [합성 계약 증거](evidence/discord-contract-001/summary.md)는 실제 전송 없이 48건 회귀를 확인했으며 현재 예약 Runner와 실전 연결은 별도다.
- [10-D Windows 호스트 예약 감지](evidence/ops-host-scheduled-006/summary.md): [등록 스크립트](register_host_monitor.ps1)와 [실행기](run_host_monitor.py)로 PC에서 30분 간격 합성 Pages HTTPS/SHA 읽기 점검을 실행하고 저장소 외부 사용자 로컬 SQLite에 기록한다. 2026-12-01 17:20 KST 실제 자동 발화·정상 종료 `0`, 4회 실행 간 누적 4건 **PASS**. Discord 미발송은 ACK로 기록하지 않으며, GitHub `schedule` 이벤트는 여전히 관찰되지 않았다. PC 전원/계정/스케줄러가 독립 오프호스트 모니터를 대체하지 않는다.

## 운영 전 미충족

- 10-A: [GitHub 원격 CI 002](evidence/github-actions-002/summary.md)에서 최신 run/커밋/합성 산출물 digest 일치와 `merge_group` 지원, [branch-protection-001](evidence/branch-protection-001/summary.md)에서 `main` 보호와 필수 두 검사 적용, [실제 승인형 Pages 배포](evidence/pages-ci-deploy-001/summary.md)에서 정상 경로의 바이트 일치 **PASS**를 확인했다.
- 10-A provider 경계: [provider-bypass-001](evidence/provider-bypass-001/summary.md)의 실제 우회는 기술적 **FAIL**로 보존한다. 다만 [D-009](../../docs/DECISIONS.md)의 개인 계정 관리자 예외 `ACCEPTED_RISK`에 따라 **관리자 직접 쓰기 기술적 차단은 `NOT_REQUIRED`**다. 정상 배포의 CI·승인 요건은 그대로 유지한다.
- 10-B: Django `check --deploy`를 실제 CI에서 실행하고 운영형 합성 보안 설정을 회귀로 고정했다. 실제 커스텀 도메인의 HSTS 하위 도메인/preload, 공급자 비밀 저장소·Dependabot·제품 환경 검증은 미실행이다.
- 10-C: [실제 격리 Cloudflare rollback](evidence/cloud-release-001/summary.md)에서 같은 최신 안전 후보 두 production deployment의 rollback과 사후 30/30 바이트 일치를 확인했다. 두 고유 URL은 rollback 후에도 공개되므로 SP-04 제거 게이트가 계속 필요하고, 오래된 안전 sequence/비호환 schema를 가진 실제 provider rollback 거부·실제 DB migration/rollback은 미실행이다.
- 10-C DB schema: [schema-migration-002](evidence/schema-migration-002/summary.md)에서 일회용 PG17의 실제 v2↔v3 migration/rollback, 실패 transaction 원상복구, schema v3의 구버전 앱 rollback 차단 **13/13 PASS**. 제품 Django migration·운영 DB는 별도다.
- 10-C Django ORM: [django-migration-003](evidence/django-migration-003/summary.md)에서 검증 전용 Django 모델의 실제 PostgreSQL 17 migration 전진·후퇴·실패 원상복구와 릴리스 차단 **17/17 PASS**. 최종 제품 모델·운영 DB 검증은 여전히 NOT_RUN이다.
- 10-D: SP-10 전용 Pages의 정상 canonical과 unavailable deployment alias를 외부 probe가 구분했고 네 합성 사건의 알림 중복·재시도 후보 **13/13 PASS**. 실제 전체 앱 OFF, durable 원장/스케줄러, Discord 실제 전달·수신·실패·중복은 미실행이다.
- 10-D 로컬 실제 종료: [local-app-off-002](evidence/local-app-off-002/summary.md)에서 격리 합성 Django 프로세스를 실제 종료·재시작해 장애/복구 및 중복·재발 알림 **2회 각 10/10 PASS**. GitHub 필수 CI에도 포함했다. 클라우드 전체 앱 OFF와 Discord 실전 전달은 NOT_RUN이다.

[실측 결과](RESULT.md), [검증 원시 로그](evidence/local-release-002/result.json).
