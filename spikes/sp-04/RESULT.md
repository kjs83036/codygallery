# SP-04 결과 — 진행 중

## local-block-001 (2026-11-30 KST)

- 초기 로컬 합성 [`test-results.xml`](evidence/local-block-001/test-results.xml) **10/10 PASS**. 후속 SP-03 통합 시 **11/11 PASS**로 회귀를 확장했다.
- 삭제 대상 URL 안전 차단 후 HTML/catalog 신규 요청 **각각 5/5 점검 상태**, 안전한 새 스냅샷 후 기존 URL 재노출 0, 발행 전 오류 상태에서도 5회 점검 유지.
- 오래된 발행 실행 거부·옛 활성 포인터 강제 복원 후 5회 점검, 안전 기록 누락/손상·쓰기 오류 때 fail-closed, 로컬 스냅샷 직접 URL 5회 404, 동시 활성화 시 같은 manifest에서 검증/제공을 확인. 독립 검토에서 발견한 **안전 기록 유실 후 프로세스 재시작 재노출** 위험을 해결하기 위해 기존 데이터가 있는 폴더의 빈 안전 기록 자동 재생성을 거부하고, 긴급 차단 쓰기 중 디렉터리 외부 `safety-pending`으로 재시작 후에도 점검 상태를 유지한다. 외부 최소 안전 세대 기록(`safety-anchor`)보다 오래된 정상 JSON 복원도 점검으로 전환하는 회귀 2개 PASS.
- **04-A/B/D/E 및 로컬 경로 일부 PASS**, 실제 CDN hit/miss·과거 배포 URL·객체 경로·복수 서버 fail-closed/운영 알림·정책/성능 반복 04-C/F는 **NOT_RUN**. 만료된 서비스 밖 복제본을 소급 삭제할 수 있다는 주장은 하지 않는다.
- SP-04 전체 **IN_PROGRESS**. 로컬 anchor와 ledger를 **같은 상위 디스크/백업 단위로 함께 롤백하는 경우**의 방지는 아직 검증되지 않았다. 독립적인 안전 저장소·원격 캐시 차단이 필요하다. 기존 [`cloud-002`](../sp-01/RESULT.md)에서 과거 Pages 고유 배포 URL이 계속 접근 가능함을 확인했으므로, **실제 원격 제거 게이트와 안전 복귀 경로가 검증되기 전에는 운영 공개를 허용할 수 없다.**

## 후속

SP-03 통합 실험에서 DB 변경 → 긴급 차단 → 이전 공개 HTTP `503` → 삭제 대상이 제외된 새 발행 → 로컬 HTTP `200`을 확인했다. SP-04 회귀 테스트에는 발행 중 진행하던 HTTP 응답이 끝날 때까지 긴급 차단이 대기하도록 한 단일 프로세스 경합 케이스를 추가하여 **11/11 PASS**했다. 사용자에게 이미 전달된 복제본과 실제 CDN을 소급 회수할 수 있다는 의미는 아니다.

폐기 가능한 별도 Cloudflare Pages 프로젝트에서 과거 preview·배포 URL을 포함한 통제 경로 목록과 캐시를 만들고, 삭제/차단·완료 전 공개 검증·일반 발행 중단·rollback·안전 게이트 오류/해제까지 케이스별 5회 이상 계측한다. 기존 증거용 배포를 삭제하거나 차단하지 않는다.

## remote-history-001/002 — 기존 실제 Pages URL 읽기 전용 확인 (2026-11-30 KST)

- [remote-history-002 원시 30회](evidence/remote-history-002/responses.csv) 및 [요약](evidence/remote-history-002/summary.md): 기존 `canonical`, `previous`, `then_current` 각각 `/gallery/`·`/images/card.svg` 5회 = 총 **30/30 HTTP 200**, 네트워크 오류 **0**. 두 이전 고유 배포 모두 `/gallery/` 5/5 HTTP 200 지속.
- `previous`의 이미지 `/images/card.svg`는 5/5 `200 text/html` fallback이므로 단순 status로 이미지 안전성 판정 불가. 모든 응답의 `Cache-Control`은 `public, max-age=0, must-revalidate`; `cf-cache-status`가 없으므로 **CDN hit/miss 미확인**.
- 첫 [remote-history-001](evidence/remote-history-001/responses.csv)은 응답 헤더 대소문자 처리 오류로 캐시 필드를 누락했다. 002에서 수정한 데이터로 재확인하고 원본은 보존했다.
- 기존 배포 읽기 전용: 실제 Cloudflare 인증/관리 작업이나 캐시 삭제는 **실행하지 않았다**. `Wrangler whoami` 확인 결과 **NOT_CONNECTED**, Edge Cloudflare 관리 접근 연결 미확인 → 신규 격리 Pages 프로젝트에 대한 실제 생성·배포·제거는 **BLOCKED_AUTH**. 기존 `codygallery-sp01` 프로젝트는 무변경.
- 독립 프로젝트용 V1 노출/V2 안전 합성 정적 fixture와 [CDN 조회 전용 검증기](cdn_gate_probe.py)를 준비했다. 인벤토리·marker·status·경로 보호 로컬 **26/26 PASS**([JUnit](evidence/remote-history-001/test-results.xml)); 실제 Cloudflare 새 프로젝트 HTTP 단계는 **NOT_RUN**. 상세 [리허설 절차와 안전 경계](CDN_RUNBOOK.md).
- **SP-04 전체 IN_PROGRESS.** 현재 확인한 것은 04-C의 구배포 URL 우회 위험이지 04-A~F 성공이 아니다. 외부 삭제를 보장하거나 `t_verified`를 산출하지 않았으며 실제 삭제 성공 판정은 보류한다.
