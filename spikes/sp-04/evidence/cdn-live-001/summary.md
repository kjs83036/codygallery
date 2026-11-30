# cdn-live-001 — Cloudflare Pages 격리 실환경 배포 제거

- 일자: 2026-11-30 KST. 증거 기준 소스 커밋: `d5320ec`. Wrangler 4.169.1 OAuth 및 Pages 관리 권한 확인.
- 대상: 신규 무료 실험 전용 `codygallery-sp04-20261130a`. 기존 `codygallery-sp01` 프로젝트·배포 2개는 전후 목록 조회에서 동일했고 변경하지 않았다. 실사용자 정보·토큰·운영 데이터는 사용하지 않았다.
- [검사 대상 URL](inventory.json), [V1 fixture](../../fixtures/v1), [V2 fixture](../../fixtures/v2), [원격 검사기](../../cdn_gate_probe.py), [브라우저 검사기](../../browser_gate_probe.py).

## 배포 및 삭제 식별자

| 역할 | 배포 ID / 별칭 | 작업 후 상태 |
|---|---|---|
| V1 운영(이전 고유 URL) | `042f7aed-b995-4f29-8072-2c4ee2828d97` | Wrangler 삭제 성공, URL 404 |
| V1 미리보기 | `cc0c3f2a-6f78-464d-9e06-696acfe59211` / `preview-sp04` | 활성 alias 강제 삭제 성공, 별칭 404 |
| V2 운영 | `615d9137-2ddb-4f75-9e4c-2dce587f2829` | 유일한 잔존 배포, 기본 주소·고유 주소 200 |

V1 운영과 preview는 별개의 배포였다. V2는 `main` branch에만 배포한 뒤 삭제를 검증했다. 배포 이후 프로젝트 목록에는 V2 운영 배포 하나만 남았다.

## 측정과 판정

| 증거 | 시간(UTC) | 결과 |
|---|---|---|
| [V1 첫 측정](v1-published.csv) | 09:43:20–09:43:26 | **FAIL 20/60**: 새 배포·preview의 TLS handshake 오류 40건, 기본 주소 20건 PASS. DNS 조회 성공, Windows curl `SEC_E_ILLEGAL_MESSAGE` 확인 |
| [V1 재측정](v1-published-retry.csv) | 09:44:55–09:45:01 | **PASS 60/60**: 기본·V1 고유·preview 주소 각각 4경로×5회 V1 노출 확인 |
| [V2 배포 후](v2-published.csv) | 09:45:38–09:45:47 | **PASS 80/80**: 기본·V2 고유 주소 안전, V1 고유·preview 별칭은 여전히 V1 노출. 로컬 fixture SHA256과 V1/V2 성공 응답의 CSV SHA **140/140 일치** |
| [삭제 직후](old-deleted.csv) | 09:47:16–09:47:23 | **PASS 80/80**: 기본·V2 200, 옛 V1 고유·preview 별칭 404, 4경로×5회 |
| [본문 정확성 강화 후](old-deleted-strict.csv) | 09:48:23–09:48:31 | **PASS 80/80**: V2 응답을 실제 fixture와 바이트 단위 비교, 404/410 조건 유지 |
| [격리된 Edge 브라우저](browser-gate.csv) | 09:49:55–09:50:00 | **PASS 40/40**: 4개 주소×새 브라우저 컨텍스트·같은 컨텍스트 새로고침×5회. V2 200, V1 고유·preview 404 |

- 검사기 변경: 기존에는 200 응답과 삭제 marker의 부재만으로 다른 HTML fallback을 잘못 성공 처리할 가능성이 있었다. V1/V2 파일별 본문 완전 일치로 강화하고 관련 단위 테스트 **28/28 PASS**.
- 구배포 삭제: 비대화형 Wrangler는 확인 질문에 자동 `no`를 선택하고도 프로세스 종료 코드가 0일 수 있었다. 대화형으로 V1 운영 배포 ID를 확인해 삭제했다. preview 삭제는 활성 alias 때문에 `8000035`로 거부되었고, 같은 preview V1 배포에만 `--force`를 적용해 성공했다.
- Cache-Control: V1은 `public, max-age=60`, 삭제 뒤 V2는 `no-store`가 관측됐다. `cf-cache-status` 응답 헤더가 없으므로 **CDN cache hit/miss를 입증하지 못했다**. queryless/nonce 요청을 번갈아 보냈지만 특정 캐시 거점 강제 검증은 아니다.
- 시간 기준: 삭제 직전 **마지막 관측 V1 노출** 09:45:47 UTC, 삭제 후 **최초 확인된 차단** 09:47:16 UTC, 엄격한 서버 재확인 09:48:31 UTC, 브라우저 재확인 09:50:00 UTC. 별도의 정확한 삭제 요청 `t0`/CDN 전체 `t_verified` 타임스탬프가 없으므로 **긴급 삭제 max 60초 기준 PASS는 판정하지 않는다**.

## 남은 게이트 및 자원

- **부분 PASS:** 이 격리 프로젝트의 특정 고유 배포·preview alias 제거, 서버 신규 조회, 동일 Windows·네트워크에서의 Edge 새 컨텍스트/새로고침.
- **NOT_RUN:** 독립 외부망·서로 다른 CDN PoP에서 cache hit/miss, 전체 객체 원본/우회 경로, 서비스 워커·오프라인 캐시, 배포 경합/자동 재발행, 장애 알림·권한·정책 검증(04-B/D/E/F 원격 범위).
- **BLOCKED:** 실서비스 공개·실제 학생 데이터 삭제·운영 승인. 이 증거로 전체 SP-04 또는 P0 완료를 선언하지 않는다.
- 무료 실험 프로젝트 `codygallery-sp04-20261130a`의 **안전한 V2**는 검증 증거용으로 보존한다. 프로젝트 전체 정리·삭제는 식별자/영향을 확인한 별도 범위에서 실시한다.
