# SP-04 — Cloudflare Pages 격리 실환경 제거 리허설

## 현재 상태와 권한 게이트

2026-11-30 현재 [기존 공개 URL 읽기 전용 진단](evidence/remote-history-002/summary.md)은 완료했다. **별도 신규 프로젝트·배포·삭제는 아직 NOT_RUN**. 현재 Windows에는 기존 Wrangler 인증이 없었고, Edge Cloudflare 계정 작업용 연결도 확인되지 않아 `BLOCKED_AUTH`로 분류한다. 이미 사용 중인 `codygallery-sp01` 프로젝트와 그 배포를 삭제·차단·변경하거나 공개 테스트 자료로 사용하지 않는다.

별도 승인된 무료 계정 로그인/관리 권한이 준비된 후 **새 `codygallery-sp04-<영소문자숫자 6~24자>` 프로젝트만** 사용한다. 기존 계정 프로젝트 목록 조회 결과와 신규 프로젝트 이름 충돌·요금/카드 요구 여부부터 확인한다. 카드 등록·유료 전환·프로젝트 소유권이 불확실한 변경은 중단한다.

## 실제 검증 흐름 (실행 전용 계획, 수행 결과 아님)

1. 독립 프로젝트만 생성. [`fixtures/v1`](fixtures/v1)의 **합성 삭제 후보 marker**를 production과 별도 preview branch에 각각 배포하고 `canonical`, `old_deploy`, `preview_alias` 주소 및 각 배포 ID를 안전한 로컬 인벤토리(비밀값 제외)에 기록한다. V1 노출을 각각 5회 확인하고 HTTP body SHA·cache headers를 기록한다.
2. [`fixtures/v2`](fixtures/v2)를 production에만 배포한다. 최신 `canonical` 및 `new_deploy`에는 합성 후보가 없어야 하지만 오래된 고유 URL과 preview alias에 남아 있을 수 있다. **`v2_published` 게이트에서 기대대로 오래된 노출이 재현돼도 이는 삭제 성공이 아니다.** 일반 배포가 긴급 삭제의 대안이 될 수 없음을 입증하는 단계다.
3. 격리 프로젝트의 **V1 deployment ID와 preview V1 deployment ID가 명확히 일치할 때만** Cloudflare Pages deployment delete API/공식 Wrangler 명령으로 해당 배포를 삭제한다. 삭제 실패·active alias 에러를 기록하고 필요 시 미리보기 alias 정책을 검토한다. 기존 프로젝트의 deployment ID를 입력하거나 production 최신 V2를 삭제하지 않는다.
4. [`cdn_gate_probe.py`](cdn_gate_probe.py)의 `old_deleted` 게이트를 최소 5회 실행한다. `canonical`/`new_deploy`의 HTML·catalog·image·sitemap은 삭제 후보가 없어야 하고, `old_deploy`와 `preview_alias`에서는 이전 배포가 **HTTP 404/410**이어야 한다. 200 상태의 HTML fallback, redirect, 503 및 네트워크 오류를 자동 성공으로 간주하지 않는다. Cloudflare가 다른 삭제 응답을 반환하면 원시 증거로 기록하고 별도 판정한다.
5. 각 단계의 `t0`, 차단 확인 `t_block`, 마지막 노출 `t_last_seen`, 전체 확인 `t_verified`, 안전 재발행 `t_resume`을 기록한다. 사용자 합의 전 잠정 max 60초 기준을 사후 완화하지 않는다. 캐시 hit/miss, 일반·고유·미리보기, 신규·웜 브라우저, 독립 네트워크를 각각 실측한다.
6. 같은 격리 프로젝트의 안전한 V2 동작을 확인하고, **프로젝트 정리/삭제는 식별자·영향 검토를 거쳐 별도 승인 경계에 따라 수행**한다. 정리 후 도메인 재접속 상태와 잔존 자원 목록도 증거로 남긴다.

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
