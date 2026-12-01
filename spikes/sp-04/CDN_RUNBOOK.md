# SP-04 — Cloudflare Pages 격리 실환경 제거 리허설

## 현재 상태와 권한 게이트

2026-11-30 Wrangler 인증 후 [cdn-live-001 실측](evidence/cdn-live-001/summary.md)에서 **별도 신규 프로젝트·V1/preview/V2 배포·과거 고유 배포/preview 삭제 및 HTTP·Edge 검증을 완료했다**. 이전 [기존 공개 URL 읽기 전용 진단](evidence/remote-history-002/summary.md)의 당시 `BLOCKED_AUTH`는 해소됐다. 기존 `codygallery-sp01` 프로젝트와 그 배포는 변경하지 않는다.

별도 승인된 무료 계정 로그인/관리 권한이 준비된 후 **새 `codygallery-sp04-<영소문자숫자 6~24자>` 프로젝트만** 사용한다. 기존 계정 프로젝트 목록 조회 결과와 신규 프로젝트 이름 충돌·요금/카드 요구 여부부터 확인한다. 카드 등록·유료 전환·프로젝트 소유권이 불확실한 변경은 중단한다.

## 실제 검증 흐름 (실행 전용 계획, 수행 결과 아님)

1. 독립 프로젝트만 생성. [`fixtures/v1`](fixtures/v1)의 **합성 삭제 후보 marker**를 production과 별도 preview branch에 각각 배포하고 `canonical`, `old_deploy`, `preview_alias` 주소 및 각 배포 ID를 안전한 로컬 인벤토리(비밀값 제외)에 기록한다. V1 노출을 각각 5회 확인하고 HTTP body SHA·cache headers를 기록한다.
2. [`fixtures/v2`](fixtures/v2)를 production에만 배포한다. 최신 `canonical` 및 `new_deploy`에는 합성 후보가 없어야 하지만 오래된 고유 URL과 preview alias에 남아 있을 수 있다. **`v2_published` 게이트에서 기대대로 오래된 노출이 재현돼도 이는 삭제 성공이 아니다.** 일반 배포가 긴급 삭제의 대안이 될 수 없음을 입증하는 단계다.
3. 격리 프로젝트의 **V1 deployment ID와 preview V1 deployment ID가 명확히 일치할 때만** Cloudflare Pages deployment delete API/공식 Wrangler 명령으로 해당 배포를 삭제한다. 삭제 실패·active alias 에러를 기록하고 필요 시 미리보기 alias 정책을 검토한다. 기존 프로젝트의 deployment ID를 입력하거나 production 최신 V2를 삭제하지 않는다.
4. [`cdn_gate_probe.py`](cdn_gate_probe.py)의 `old_deleted` 게이트를 최소 5회 실행한다. `canonical`/`new_deploy`의 HTML·catalog·image·sitemap은 삭제 후보가 없어야 하고, `old_deploy`와 `preview_alias`에서는 이전 배포가 **HTTP 404/410**이어야 한다. 200 상태의 HTML fallback, redirect, 503 및 네트워크 오류를 자동 성공으로 간주하지 않는다. Cloudflare가 다른 삭제 응답을 반환하면 원시 증거로 기록하고 별도 판정한다.
5. 각 단계의 `t0`, 차단 확인 `t_block`, 마지막 노출 `t_last_seen`, 전체 확인 `t_verified`, 안전 재발행 `t_resume`을 기록한다. 사용자 합의 전 잠정 max 60초 기준을 사후 완화하지 않는다. 캐시 hit/miss, 일반·고유·미리보기, 신규·웜 브라우저, 독립 네트워크를 각각 실측한다.
6. 같은 격리 프로젝트의 안전한 V2 동작을 확인하고, **프로젝트 정리/삭제는 식별자·영향 검토를 거쳐 별도 승인 경계에 따라 수행**한다. 정리 후 도메인 재접속 상태와 잔존 자원 목록도 증거로 남긴다.

### cdn-live-001에서 확인한 실행상 주의점

**SP-10 현존 증거 프로젝트의 삭제 전 사전 게이트:** [read-only 001](../sp-10/evidence/provider-preflight-001/summary.md)에 따라 Cloudflare `deployment list` 순서·canonical HTTP 동일 바이트만으로 활성 ID를 추정하지 않는다. 프로젝트 API의 `canonical_deployment.id`와 `latest_deployment.id`가 보호할 최신 배포 ID와 같고, 과거 두 대상의 전체 UUID·`aliases=[]`·환경/branch·도메인 범위가 일치한 경우만 **삭제 전 검토 후보**가 된다. 이 검사는 삭제를 자동 승인하거나 실행하지 않는다. 새 배포·alias 변경/경합·공급자 상세 접근 불가는 즉시 중단하며, 실제 삭제 시 `t0`를 선행 기록하고 이후 최소 5회와 별도 PoP/브라우저를 재검증해야 한다. 기존 증거 프로젝트 제거는 현재 금지 경계를 유지한다.

2026-12-01 [별칭 독립 조회·이중 읽기](../sp-10/evidence/provider-preflight-003/summary.md): 공급자 API의 과거 배포 `aliases:null`을 빈 배열로 소급 해석하지 않는다. 대시보드에서는 사용자 설정 도메인 미등록, Production 3건·분기 `main`을 확인했지만 모든 preview/branch alias 부재는 확인 불가했다. 읽기 전용 공급자 스냅샷을 **연속 두 번** 조회해 배포/도메인/alias 변경을 거부하는 게이트를 추가했다. 두 조회가 일치해도 실제 삭제 직전 원자적인 배포 고정 보증은 아니며, 발행 중지/안전 원장·승인·독립 PoP·복귀 준비 없이는 **삭제 금지**다.

[별칭 경로 CLI 독립 확인](../sp-10/evidence/alias-scope-001/summary.md): 인증된 Wrangler `--environment production`/ `--environment preview` 및 `pages project list --json`의 **읽기 전용 3개 조회**로 Preview 0건, 해당 프로젝트 사용자 지정 도메인 0건, 기존 Production 3건 일치를 확인한다. 이 `PASS_SCOPE_ONLY`는 전체 alias 부재 확인이나 삭제 승인이 아니며, 새 Preview/도메인·예상 밖 Production이 발견되면 차단한다.

- 새 Pages 프로젝트의 첫 배포 직후 고유 배포·preview 별칭에서 DNS가 성공해도 TLS handshake가 일시적으로 실패했다. 최초 실패 표본을 보존하고 TLS 정상화 뒤 V1 노출을 재검증했다.
- Wrangler 비대화형 `pages deployment delete`는 확인 질문에 자동 `no`를 선택한 상태에서도 exit code 0을 반환할 수 있다. **성공 메시지와 삭제 이후 배포 목록·원격 HTTP를 함께 확인**한다.
- 활성 preview alias가 있는 V1 삭제는 일반 명령에서 `8000035`로 거부됐다. 해당 실험 프로젝트의 식별자를 재확인한 뒤 `--force`로 삭제에 성공했고 alias도 404가 됐다. `--force`는 범용 자동화 기본값이 아니다.
- 원격 응답을 V1/V2 fixture의 정확한 바이트와 비교해야 한다. 단순 HTTP 200 또는 marker 부재는 HTML fallback을 놓칠 수 있다. [Edge 브라우저 검사기](browser_gate_probe.py)는 `old_deleted` 시점의 신규 컨텍스트·재방문 5회씩을 추가 확인한다.
- 특정 격리 URL의 404는 전체 CDN PoP의 캐시 완전 삭제, 운영 정책 승인 또는 max 60초 달성을 의미하지 않는다. 소유·경로 인벤토리, 별도 네트워크/PoP, 정확한 삭제 `t0`, 경합·장애·알림 증거가 더 필요하다.

## 자동 검사의 보호 범위

`cdn_gate_probe.py`는 합성 `codygallery-sp04-*` HTTPS hostname 외에는 실행을 거부하고 HTTP 조회만 수행한다. 인벤토리 JSON 구조 예시는 아래와 같다. **예시는 실제 생성/등록된 URL이 아니다.** `preview_alias`는 미리보기 V1에 고정된 별도 branch를 사용하는 경우에만 지정한다.

```json
{
  "project": "codygallery-sp04-test123",
  "urls": {
    "canonical": "https://codygallery-sp04-test123.pages.dev",
    "old_deploy": "https://abc123.codygallery-sp04-test123.pages.dev",
    "new_deploy": "https://xyz456.codygallery-sp04-test123.pages.dev",
    "preview_alias": "https://preview-sp04.codygallery-sp04-test123.pages.dev"
  }
}
```

`--phase v1_published`, `--phase v2_published`, `--phase old_deleted`를 구분해 각 단계의 원시 CSV와 요약 JSON을 남긴다. **측정 전 프로젝트·고유 배포 ID·미리보기 alias는 공급자 대시보드의 사실값과 대조**해야 한다. 이 검사는 브라우저/다른 PoP 및 CDN purge API 응답 검증을 자동 대체하지 않는다.

참조: [Cloudflare preview의 고유 URL 유지](https://developers.cloudflare.com/pages/configuration/preview-deployments/), [삭제 시 고유 URL 중단](https://developers.cloudflare.com/pages/platform/limits/), [Wrangler Pages 명령](https://developers.cloudflare.com/workers/wrangler/commands/pages/).
