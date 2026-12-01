# SP-04 — 긴급 제거·캐시·우회 경로 안전성

- 기준: [`TECHNICAL_VALIDATION.md` 04-A~F](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `local-block-001`은 SP-03 합성 발행기 위에 **별도의 안전 기록**을 올려 로컬 게이트의 점검 전환을 검증한다. [remote-history-002](evidence/remote-history-002/summary.md)에서 기존 Cloudflare Pages 과거 고유 URL의 잔존을 실측했고, [cdn-live-001](evidence/cdn-live-001/summary.md)에서 **별도 Cloudflare Pages 격리 프로젝트 V1/V2 배포·과거 고유 배포와 preview 삭제 및 새 Edge 브라우저 검증**을 실행했다. CDN hit/miss·타 PoP·실서비스 전체 경로·운영 인증·알림은 **NOT_RUN**이다.
- [추가 격리 삭제·전파 계측](evidence/cdn-gated-removal-003/summary.md): 신규 소유 Pages 프로젝트에서 V1→V2 원격 바이트 **60/60**, 사전 신원·Preview 0건 확인 후 V1만 일반 삭제. 즉시 잔존 후 최종 404 **60/60 두 번 PASS**, 하지만 최초 전 경로 안전 확인까지 **80.469초**로 제안된 max 60초 게이트 **FAIL**. 기존 증거용 Pages 배포는 보존했고 과거 `aliases:null` 삭제 차단은 유지한다.
- [별도 GitHub Runner 원시 실패 분석](evidence/cdn-other-vantage-001/summary.md): MSP 노드에서 과거 URL 20/20 404, 최신 HTTP 200 본문 40건은 Windows 업로드 CRLF와 정확 SHA 일치했지만 Ubuntu checkout LF 기대값으로 `20/60 FAIL`을 기록했다. 원시 실패는 보존하고 GitHub workflow의 기대 바이트만 명시적으로 보정했다.
- [수정 후 별도 GitHub Runner 실측](evidence/cdn-other-vantage-002/summary.md): GitHub #46578814402에서 CF-Ray SEA 60/60, 과거 고유 URL 20/20 404 및 최신 V2 40/40 정확 바이트 **60/60 PASS**. 이 실측은 max 60초 삭제 기준 FAIL이나 보존된 SP-10 증거용 별칭 미확정 경계를 바꾸지 않는다.
- [신규 Worker + Durable Object 공개 게이트 후보](gate-worker/README.md): 기존 Pages를 변경하지 않고 새 무료 합성 Worker를 배포해 매 요청 강한 일관성 상태를 확인. 초기 원장 없음 503, V1 차단과 V2 복구·오래된 세대 거부를 원격 검증했다. [최종 원시 003](gate-worker/evidence/live-003/result.json)은 **6/6 PASS**, 20회 503 전체 차단 확인까지 **11.906초**. 최초 검증기 오판·토큰 교체 직후 403 실패는 그대로 보존하며, 글로벌 60초 SLA·운영 자료·과거 Pages URL 차단은 미검증이다.
- [안전한 정적 shell + 동적 Worker API](safe-shell/README.md) 합성 후보: 작품 데이터 없는 네 개 정적 파일만 Workers Static Assets로 제공하고 `/api/catalog`·삭제 이미지 경로는 요청마다 안전 원장을 검증하는 Worker로 결선하도록 구성했다. 프런트 DOM의 15초 재확인·포커스/복귀 갱신·오류 시 카드 제거 및 JS/API 차단 경계를 회귀 검증했으며 기존 Pages 이전 버전에는 소급 적용되지 않는다.
- [정적 shell/동적 안전 API 실제 원격](gate-worker/evidence/mediated-github-remote-001/summary.md): 신규 Worker LAX 최종 30/30 PASS, 별도 GitHub MSP shell/API 30/30 + 기존 DO 20/20 **총 50/50 PASS**. 첫 버전 전파 LAX 28/30 FAIL은 보존. 기존 정적 Pages의 80.469초/60초 FAIL과 과거 URL 제거 BLOCKED는 계속 적용한다.
- 긴급 차단 목록에 있는 URL이 현재 catalog에 있거나 안전 기록이 없거나 손상되면 신규 로컬 HTTP 조회에 `503 maintenance`를 반환한다. 발행기가 중단돼도 점검 상태를 유지하고 안전한 신규 스냅샷 후 정상화한다.

## 로컬 실행

Python 3.12 / pytest에서 `python -m pytest spikes/sp-04/tests -q --junitxml=spikes/sp-04/evidence/local-block-001/test-results.xml` 실행. 다른 파일이나 공급자 배포를 삭제하지 않으며 `127.0.0.1` 임시 로컬 서버만 사용한다. 제어 경로의 신규 조회와 이미 시작된 브라우저 요청/캐시를 구분한다.

실제 Cloudflare 검증은 [CDN_RUNBOOK.md](CDN_RUNBOOK.md), 격리 v1/v2 [fixtures](fixtures/v1), [외부 응답 검사기](cdn_gate_probe.py), [Edge 브라우저 검사기](browser_gate_probe.py)를 사용한다. 실행 결과는 [cdn-live-001](evidence/cdn-live-001/summary.md)에 있다. 로컬 단위 테스트가 배포 성공을 증명하지 않는다.

**주의:** 안전 기록 실패 시 해당 **단일 프로세스**는 비공개로 전환하지만 다중 노드 장애·기존 immutable Pages 배포 URL을 막지는 못한다. 합성 `safety-anchor`는 공개본 디렉터리 밖에 최소 안전 세대를 저장하므로 **공개본만의 이전 백업 복원**은 막지만, 전체 상위 디스크/anchor까지 함께 롤백하면 불변성이 입증되지 않았다. 운영 서비스에 채택하기 전에 별도 신뢰 저장소의 안전 기록, 실제 CDN/이전 배포/객체 경로 inventory, 복구·알림 및 사용자 정책 TBD-02/09/10을 확인해야 한다. [결과](RESULT.md).
