# SP-04 정적 안전 shell 합성 후보

`public/index.html`, `public/styles.css`, `public/app.mjs`, `public/catalog.mjs`는 작품명·링크·이미지 바이트를 정적 파일이나 버전별 빌드에 보관하지 않는다. **배포 자산 디렉터리는 `public/`만 지정**하여 `tests/`·이 README가 공개되지 않도록 한다. 최초 표시와 열린 탭의 15초 주기·focus/pageshow/숨김 탭 복귀 때마다 **동일 오리진** `/api/catalog`을 `GET`/`cache:no-store`로 새로 조회한다. 정적 shell에는 표시할 실제 작품 데이터가 없다.

동적 API 계약은 `{ "version": "v1" | "v2", "items": [{ "id", "title", "href", "image" }] }`이며, 합성 `v2`에는 항목이 없어야 한다. 카드 제목은 `textContent`로만, 새 탭 링크는 HTTPS `example.com` 단일 origin과 `noopener noreferrer`만, 이미지는 같은 origin의 `/api/images/` 경로만 허용한다. 원격 이미지 URL이나 `data:`/`javascript:` URL을 정적 파일에 넣지 않는다.

API의 503/비정상 HTTP·타임아웃·잘못된 JSON/스키마·응답 캐시 허용 등 모든 오류는 이전 카드와 링크를 제거해 점검 안내를 표시한다. 정적 shell은 캐시 가능하지만 **카탈로그와 이미지 응답에는 반드시 `Cache-Control: no-store`**, 요청별 최신 안전 게이트와 오류 시 503/404를 적용해야 한다. 기존 `gate-worker`의 API 계약을 따르며, [Wrangler 정적 Assets 바인딩](../gate-worker/wrangler.jsonc)을 같은 Worker origin에 연결했다. 실제 클라우드 배포의 바이트·경로 검증은 아직 별도 단계다.

```powershell
node --test spikes/sp-04/safe-shell/tests/*.test.mjs
```

정적 shell/DO API 결선은 [신규 무료 Worker에서 실제 HTTPS 30/30 PASS](../gate-worker/evidence/mediated-live-002/summary.md)로 추가 검증했다. 기존 Pages URL, 사용자 작품, 운영 이미지 및 Discord에는 쓰지 않았다. **실제 브라우저 DOM 현장 검증은 NOT_RUN**이다. 최초 요청에 성공한 뒤 앱이 차단되기 전 이미 사용자 단말에 내려간 데이터는 회수할 수 없다. 15초 클라이언트 재검증도 브라우저 일시중단·네트워크와 서버측 긴급 차단 SLA를 대신하지 않는다.

**비공개 R2 UI 합성 후보:** 기존 안전 shell에서 `/?private-media=1`을 열면 `GET /api/media/catalog`을 선택한다. 정확한 세대·항목·동일 오리진 WebP 경로를 검사하여 같은 카드 DOM에 렌더링한다. 실제 버킷이 없으면 API 503으로 기존 카드를 제거한다. [로컬 UI 연결 14/14 PASS](../gate-worker/evidence/media-ui-local-002/summary.md); R2 계정 구독 비활성화로 실제 저장소/클라우드 바인딩·브라우저 E2E는 미실행이다. 기존 기본 `/api/catalog`과 배포 4파일 구성은 유지했다.
