# SP-04/SP-10 공급자 실제 이중 GET 승인 후 증거 — read-only 004 (2026-12-01 KST)

## 실행 및 원본

- 사용자가 GitHub Environment `sp10-pages-probe`를 승인한 후 [보호된 실제 GitHub Actions #46563158296](https://github.com/kjs83036/codygallery/actions/runs/46563158296)이 실행됐다. 실행 HEAD는 `87627e62f5e5486562e90bad1a177ffb3da584ce`; GitHub 로그의 API 조회 단계 후 `{"status":"BLOCKED","blockers":["historical_deployment_alias_or_unknown"]}`가 출력되고 **exit code 2**로 종료했다. GitHub job은 `completed/failure`이나 이는 공급자 로그인 실패가 아니라 **의도된 안전 차단**이다.
- GitHub 아티팩트 `sp10-provider-readonly-46563158296` (ID `15447568236`, digest `sha256:277ab0fbb8c44f2c9adaf19bd44832920a3c4e988d0b5a2c9f015f6c0ceabd88`)에서 비밀값을 제외한 [두 시점 스냅샷](double-read.json), [현재 프로젝트](project.json), [배포 인벤토리](deployments.json), [과거 배포 상세](historical.json), [최종 사전검사](preflight.json)를 다운로드했다. 파일별 필드 허용 목록을 검사하고 두 시점과 별도로 저장된 최신 파일 내용의 일치를 확인했다. 공급자 원시 계정 ID·토큰·그 외 비필수 속성은 저장하지 않았다.

## 실측 판정

| 검증 항목 | 결과 |
| --- | --- |
| 공급자 API 프로젝트·전체 Production 배포·과거 두 상세 2회 GET | **실제 실행 PASS** |
| 1차/2차 동일 스냅샷 | **PASS** (`provider_state_stable=true`) |
| 활성 `canonical_deployment.id`와 `latest_deployment.id` | **PASS** (모두 `23f0d23b-7bd3-4e60-8314-292ef74cc9e3`) |
| 전체 Production 배포 목록 | **PASS** (3개, 이전 고정 인벤토리와 일치) |
| 과거 2개 배포 alias 상태 | **BLOCKED** (1·2차 모두 `aliases:null`, 별칭 미연결 증명 아님) |
| 삭제 전 사전 게이트 | **BLOCKED**, `historical_deployment_alias_or_unknown` |
| 실제 삭제 승인/실행 | **NOT_RUN** (모두 `false`) |

- 이중 GET 사이 변경이 없다는 것은 **그 두 관찰 시점에 한정**한 증거다. 배포 잠금/원자성 보증이나 과거 고유 URL 회수의 완료 증거가 아니다. 또한 이 워크플로는 HTTP/CDN 원격 URL 재측정을 포함하지 않는다. 가장 최근 별도 [HTTP 읽기 전용 증거](../provider-preflight-003/remote-history/summary.json)는 canonical 정확 바이트 **6/6 PASS**, 과거 URL 접근 **12/12 HTTP 200**, 제거 **0/12 FAIL**이다.
- 신규 실제 이중 조회 결과를 [회귀](../../tests/test_provider_removal_preflight.py)에 고정했다. SP-04/SP-10 전체 로컬 관련 테스트 **145 PASS**, Python 컴파일 및 Git diff 공백 확인 **PASS**.
- **운영 제한:** 기존 증거용 Cloudflare 배포·도메인·캐시·GitHub Environment·AWS·Neon은 수정하지 않았다. Provider Pages Write 직접 우회 **FAIL**, SP-04/SP-10 **IN_PROGRESS**, 실서비스 공개 **BLOCKED** 유지.

## 다음 작업

- 과거 두 배포가 어떤 branch/preview 별칭에도 연결되지 않았다는 **독립 공급자 근거**를 확보하기 전에는 `aliases:null`을 `[]`로 해석하거나 삭제를 실행하지 않는다.
- 별칭 상태가 확인돼도 안전 발행 정지/롤백·독립 원장, 삭제 대상 재확인, `t0`/최종 차단 시각, 여러 PoP/브라우저 실측, 비원자적 GET 경합 대응을 별도로 검증해야 한다.
