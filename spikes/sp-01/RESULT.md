# SP-01 로컬 결과 (local-001)
- 상태: local-001 당시 부분 성공. 전체 SP-01은 이후 cloud-013까지 진행했지만 여전히 미완료.
- 기준: 공개 p95 2000ms, 실제 cold p95 10000ms(제안).
- pytest 4/4, Django check 성공, Docker 비관리자 UID 1000.
- HTTP 활성 30/30, p50 4.31ms, p95 24.56ms, max 27.73ms.
- 브라우저 각 30/30, p95 LCP/카드/링크(ms): PC cold 72/73.9/105.2, PC warm 48/60.4/96.7, 모바일 cold 56/63.8/98.3, 모바일 warm 56/62.8/91.9.
- 실제 Django 컨테이너 OFF, 추천/수강생 각각 5/5 새 탭 목적지 검증 성공.
- 증거: evidence/local-001/*.csv, test-results.xml.
- 제한: loopback, 모바일 viewport만 적용, PC와 모바일 페이지가 다름, 실제 외부 링크 대신 합성 목적지, SQLite, 모의 DB 장애. 브라우저 카드/링크 측정은 Playwright 관찰 시점 근사치, LCP는 관찰 종료 시점의 값. 클라우드 실제 휴면, PostgreSQL, Discord 장애, 안전 제어, 긴급 제거 및 비용 한도 실증 NOT_RUN.
- 다음: 계정 무료 플랜/과금 경계 확인 후 동일 페이지·네트워크 조건으로 클라우드 배포 및 측정. SP-03/04/07 이후 최종 재판정.

## local-002 보완 검증
- pytest 6/6, pip check/dry-run 및 Docker 재빌드 PASS.
- 추천/수강생 × PC/모바일 × cold/warm 각 30회, 총 240/240 성공. 캐시 준비 4/4 별도.
- p95 LCP/카드/링크(ms): 추천 PC cold 68/124.3/164, warm 44/108/147.8, 모바일 cold 396/403.1/442, warm 40/87/143.8; 수강생 PC cold 60/115.2/156.3, warm 40/83.4/121.1, 모바일 cold 400/409.3/446.2, warm 36/82.4/122.
- 실제 PostgreSQL 17.12: probe 30/30(p95 25.95ms), readyz 30/30(p95 31.12ms), DB OFF 응답 15/15, DB OFF 링크 10/10, Django OFF 링크 10/10. 실험 컨테이너·네트워크 정리 성공.
- 초기 및 보완 합계 495/495 표본 성공(서로 다른 조건의 합계, 단일 통계 모집단 아님). warm 준비 4회와 단위 테스트는 별도.
- 로컬 01-B 기준 충족. 01-D 로컬 부분 충족. 클라우드 01-B/C/D 및 안전 제어/Discord, 01-A/E 전체 NOT_RUN 또는 부분 진행. SP-01 전체 미완료.
- 측정 한계: 로컬 CDN 모의 캐시, CDP 네트워크 제한, 단일 작은 SVG 재사용, 카드/링크는 자동화 관찰 근사치, 일부 DB/브라우저 실험 병행. 실제 클라우드 비교로 일반화 금지.
- 증거: evidence/local-002/, 배포 전 조건: DEPLOYMENT_GATE.md.

## cloud-001 무료 클라우드 실측 (2026-11-29)
- 실제 서비스: Cloudflare Pages `https://codygallery-sp01.pages.dev`, Render Free `https://codygallery-sp01-api.onrender.com`, Neon Free 기존 `codygallery`(싱가포르). Render는 Ohio 리전이어서 DB와 리전이 다르다. 카드/유료 플랜 변경 없음.
- 최초 Pages 업로드 ZIP의 Windows 경로 구분자 문제로 `/images/card.svg`가 HTML 폴백되는 문제 재현. ZIP 엔트리 경로를 `/`로 재작성하고 두 번째 프로덕션 배포 성공. `/`, `/gallery/`, `/destination`, `/style.css`, `/images/card.svg` HTTP 200 및 로컬 fixture SHA-256 전부 일치(5/5). Cloudflare는 `/destination.html`을 `/destination`으로 정규화한다.
- 브라우저: 추천/수강생 × PC/모바일 × 새 브라우저 컨텍스트 cold/캐시 warm, 각 30회 **240/240 PASS**. 캐시 준비는 별도 4회. 실제 카드 25개, 이미지 로드, 새 탭 링크 클릭 2/2 성공. 여기서 cold는 **브라우저 캐시 cold**이며 Render/Neon의 실제 휴면 복귀가 아니다.
- p95 LCP/첫 카드/링크(ms): 추천 PC cold 164/176.6/214.2, warm 104/124.2/161.7; 추천 모바일 cold 416/425.9/468.6, warm 392/395.8/433.4; 수강생 PC cold 152/166.5/202.7, warm 84/112.9/151.1; 수강생 모바일 cold 412/424/463.9, warm 396/403.5/442.4. **모든 브라우저 조건의 2초 기준 PASS**.
- Render 무료 인스턴스(0.1 CPU/512MB), `feat/sp-01-cloud-spike` 브랜치 `ed52f61`, Docker 작업 디렉터리 `spikes/sp-01`. 관리 콘솔 `Deploy succeeded | Live` 확인. Django `/healthz/`, `/readyz/`, `/probe/` HTTP 200 및 `X-Spike: codygallery-sp01`; Neon DB 준비 조회 성공. 네 환경변수는 Render 비밀 설정으로만 등록했다.
- 활성 API 측정: `/probe/` **30/30 PASS**, HTTP duration p50 **204.6ms**, p95 **238.9ms**, max **573.0ms**. `/readyz/` **30/30 PASS**, p50 **1893.0ms**, p95 **2320.8ms**, max **2379.0ms**. 별도 초기 `/readyz/`의 DB Server-Timing **2845.01ms**는 이 30회와 별도. 이 값으로 휴면 cold를 추정하지 않는다.
- 원시 증거: `evidence/cloud-001/`의 브라우저 8 CSV, 정적 원본 해시 대조, 실제 클릭 2회, API 2 CSV. 조건이 달라 표본 합계는 한 통계 모집단이 아니다.
- **cloud-001 종료 시점의 전체 SP-01 상태는 IN_PROGRESS**: 당시 Render 자연 유휴 cold 10회 이상, Neon 휴면 복귀, 실제 DB/백엔드 장애·Discord 실패, 안전 제어·긴급 제거·캐시 전파 및 01-E 실비용/쿼터 실증이 남아 있었다. 이후 cloud-002에서 일부를 추가 검증했다. Render 콘솔은 무료 인스턴스 복귀가 50초 이상 지연될 수 있다고 안내하며, 제안한 서버 cold p95 10초 충족을 보장하지 않는다. Ohio↔싱가포르 리전 불일치는 후속 비교 항목이다.

### cloud-001 실제 백엔드 중단 보완
- Render 관리 콘솔에서 무료 Django 서비스를 수동 Suspend하고 실제 `/healthz/` HTTP **503** 확인. 이 상태에서 Pages 추천/수강생 각 5회, 합계 **10/10 PASS**(25개 카드, SVG 이미지, 새 탭 합성 목적지 검증). 원시 증거: `evidence/cloud-001/backend-suspended-links.csv`.
- 같은 관리 콘솔에서 Resume 실행 후 Neon 준비 조회 `/readyz/` HTTP **200** 확인. 수동 재개 후 첫 측정 HTTP 경과시간 **13.68초**는 서버의 실제 유휴 절전 복귀가 아니라 관리자가 강제 중단·재개한 조건이다.
- cloud-001에서는 실제 백엔드 강제 중단에 대한 정적 공개면 독립 동작을 검증했으나 Neon 실제 장애, Discord 실패, 사용자 공개 안전 제어·긴급 제거 및 자연 유휴 cold 조건은 여전히 **NOT_RUN**이다.

### cloud-001 01-E 무료 한도 시나리오 (예비)
- 정적 실측 자산 1페이지 최대 **5,699B**(HTML, CSS, 동일 SVG 1회)의 30일 전송 추정: 일 방문 50/200/1000회면 각각 **8.55/34.19/170.97MB**. HTTP 헤더·압축·캐시·외부 이미지·봇·다중 페이지·실제 앱 API·백업 제외. 따라서 실제 제품 비용은 SP-08 실측 이미지와 실제 캐시/방문 패턴 확인 전 **확정 불가**.
- 일 변경 5/20/100건을 변경마다 배포하면 월 **150/600/3000회**: Pages Free 월 500 빌드 가정에서 중·고부하는 초과. 변경을 하루 1회로 묶으면 월 **30회**이나 긴급 제거는 별도 신속 발행 경로가 필요하다.
- Neon 가정: 평균 활성 0.25 CU, 5분 유휴 정지, 요청 균등 분산, 부하 확장 없음. DB가 **변경 때만** 활성화되면 월 약 **3.125/12.5/62.5 CUh**; **매 방문에 DB 조회**하면 약 **31.25/125/180 CUh**. 후자 중·고부하는 Free 100 CUh 가정 초과. 이 산식은 공급자의 실제 측정된 과금값이 아니라 감도 분석이다.
- Render Free 가정: 매 방문에 백엔드 요청, 15분 유휴 정지, 요청 균등 분산 시 월 활성 **375/720/720시간**. Free 월 750시간을 한 인스턴스만 쓴다는 가정이며 타 서비스·모니터링·다른 달 길이에 따라 여유 달라짐.
- 70/90% 경보 임계치(잠정): Pages 빌드 350/450회, Render 무료 인스턴스 525/675시간 및 대역폭 3.5/4.5GB, Neon compute 70/90 CUh. 실제 알림 자동 설정·한도 초과 중단·요금 청구 동작은 **NOT_RUN**.
- 원본 가정·계산: `evidence/cloud-001/cost_scenarios.csv`. 이 예비 01-E로 이미지/백업/예약/격리 비용을 대체할 수 없으며 SP-01 전체 판정은 보류.
- 2026-11-29 공식 정책 재확인: Pages Free는 월 500 빌드이며 배포는 30일 보존, 최근 100개와 현재 production은 계속 보존한다. 고유 배포 URL은 배포가 삭제되어야 중단된다. Render Free는 15분 무트래픽 후 spin-down하며 결제수단이 없는 계정에서 포함 outbound bandwidth 소진 시 Free 서비스 중단, build pipeline 소진 시 새 빌드 중단 정책을 명시한다. 이는 정책 확인이며 실제 한도 도달 실증은 아니다.

## cloud-002 자연 휴면·이전 배포 보완 (2026-11-29)
- Render Events의 22:33 수동 Resume 이후 별도 수동 이벤트 없이 Application Logs에서 22:49:09 Gunicorn 종료, 23:40:27 재기동을 확인했다. 최초 `/healthz/`는 HTTP **200**, 경과 **12,436.95ms**였으나 정확한 요청 시작 UTC가 없어 정식 시리즈에서 제외한다. 이후 23:57:28 자연 종료 후 계측한 `/healthz/`는 `2026-11-29T14:59:30.978016+00:00` 시작, HTTP **200**, **12,373.75ms**였다. Gunicorn start 로그가 14:59:27 UTC로 먼저 보여 상관을 일시 보류했지만, cloud-003에서 실제 앱 `X-Spike-Server-UTC`와 HTTP `Date`가 같은 서버 시계를 쓰며 이 시계가 클라이언트보다 약 9.02~9.13초 뒤임을 확인했다. 이전 HTTP `Date`도 같은 크기의 지연이었으므로 #2의 Gunicorn start는 클라이언트 시계로 약 14:59:36 UTC에 해당해 요청 시작 후 재기동된 흐름과 일치한다. #2를 **정식 자연 cold 1/10**으로 인정한다. 이 표본은 10초 목표를 초과했지만 n=1이라 p95 최종 판정은 보류한다. 상세 근거: `evidence/cloud-003/summary.md`.
- 재기동 직후 `/healthz/` warm 5/5는 **190.48~254.23ms**였다. 원시값: `evidence/cloud-002/render-healthz-warm-after-natural-wake.csv`.
- Neon Monitoring > System operations에서 **22:39 Suspend → 23:42 Start(375ms)** 및 **23:47 Suspend(656ms) → 23:59 Start(468ms)**를 확인했다. Render가 warm인 상태에서 두 `/readyz/`는 각각 HTTP **200**, 총 **3,258.74ms / 3,232.06ms**, DB Server-Timing **3,019.37ms / 2,970.53ms**였다. 실제 scale-to-zero 복귀 **2회**로 기록한다. 원시값: `evidence/cloud-002/neon-readyz-first-after-idle.csv`, `evidence/cloud-002/neon-readyz-after-idle-02.csv`.
- Cloudflare Pages 배포 목록의 현재 고유 URL과 이전 고유 URL이 모두 직접 접근 가능하다. 이전 배포의 `/gallery/`와 `/images/card.svg`는 둘 다 5,190B HTML 및 같은 SHA-256으로 응답해 최초 잘못된 ZIP 배포의 fallback 상태가 그대로 남아 있음을 확인했다. 두 고유 URL은 `X-Robots-Tag: noindex`라 검색엔진 색인 위험은 낮지만 직접 접근은 HTTP 200이다. 최신 배포만 갱신해서는 과거 고유 URL 제거가 보장되지 않으므로 SP-04 긴급 제거에서 별도 차단/제거 방식을 검증해야 한다. 원시 비교: `evidence/cloud-002/cloudflare-deployment-history.csv`.
- 무료 상태 재확인: Render Hobby/카드 없음/무료 인스턴스 0.2/750시간/월 $0.00. Neon Free Plan $0/month 및 프로젝트당 1GB·100 compute hours·10 branches·5GB 전송 비교 한도, 실제 표시 사용량 0.04 CU-hrs/Storage 0.03GB/History 0.01GB/Network 0GB를 확인했다. Neon 사용량 지표는 최대 1시간 지연될 수 있다. 유료 옵션은 선택하지 않았다.
- **cloud-004 (2026-11-30):** Render Application Logs에서 00:26:38 KST 자연 종료와 00:26:39 master shutdown을 확인한 뒤 instrumented `/healthz/`를 1회 실행했다. `started_at_utc=2026-11-29T15:28:51.626399+00:00`, HTTP **200**, 총 **12,363.79ms**, 같은 응답 `server_utc=2026-11-29T15:28:54.723911+00:00`. Gunicorn은 15:28:48 UTC에 재기동했다. 같은 실행의 응답 종료 추정 시각과 `server_utc` 차이 **9.266초**를 적용하면 재기동은 클라이언트 요청 시작 약 **5.640초 후**로 요청 구간 내부다. 일반 수용 규칙을 충족하므로 두 번째 정식 자연 cold 표본으로 인정한다. 원시값/상관 근거: `evidence/cloud-004/`.
- **cloud-005 (2026-11-30):** Render Events에 00:09 수동 배포 이후 추가 수동 Suspend/Resume가 없음을 확인했고, Application Logs에서 00:43:54 KST 자연 종료 후 instrumented `/healthz/`를 1회 실행했다. 시작 `2026-11-29T15:44:51.681623+00:00`, HTTP **200**, 총 **11,345.21ms**, 같은 응답 `server_utc=2026-11-29T15:45:02.969580+00:00`, Gunicorn start **15:44:57 UTC**. 응답 종료 추정시각과 앱 UTC 차이는 **0.057초**로, 재기동은 요청 시작 약 **5.376초 후** 요청 구간 내부다. 세 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-005/`.
- **cloud-006 (2026-11-30):** Application Logs에서 01:00:02 KST 자연 종료 후 instrumented `/healthz/`를 1회 측정했다. 시작 `2026-11-29T16:00:44.630781+00:00`, HTTP **200**, 총 **12,370.39ms**, 같은 응답 `server_utc=2026-11-29T16:00:57.014295+00:00`, Gunicorn start **16:00:50 UTC**. 응답 종료 추정시각과 앱 UTC 차이는 **0.013초**, 재기동은 요청 시작 **5.369초 후**로 요청 구간 내부다. 네 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-006/`.
- **cloud-007 제외 실행 (2026-11-30):** cloud-006 이후 01:15:57 KST 자연 종료 상태가 09:50까지 유지된 것을 확인한 뒤 `/healthz/`를 1회 측정했다. HTTP **200**, 총 **12,340.44ms**, 같은 응답 `server_utc`와 00:50:37 UTC Gunicorn 재기동까지 관찰했지만 측정 명령에 실제 본문과 맞지 않는 marker `healthz`를 전달해 `outcome=invalid_response`가 기록됐다. 기존 수용 규칙과 동일한 검증 결과가 아니므로 정식 시리즈에서는 제외한다. 상세: `evidence/cloud-007/`.
- **cloud-008 (2026-11-30):** cloud-007 이후 서비스를 다시 호출하지 않고 기다려 10:05:44 KST / 01:05:44 UTC 자연 종료와 master shutdown을 확인했다. 올바른 marker `ok`로 instrumented `/healthz/`를 1회 측정해 시작 `2026-11-30T01:05:56.586428+00:00`, HTTP **200**, `outcome=ok`, 총 **12,359.10ms**, 같은 응답 `server_utc=2026-11-30T01:06:11.059080+00:00`을 얻었다. Gunicorn start는 **01:06:04 UTC**, 요청 시작 **7.414초 후**로 요청 구간 내부다. 다섯 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-008/`.
- **cloud-009 (2026-11-30):** cloud-008 이후 10:21:11 KST / 01:21:11 UTC 자연 종료와 master shutdown을 확인한 뒤 instrumented `/healthz/`를 marker `ok`로 1회 측정했다. 시작 `2026-11-30T01:22:14.216271+00:00`, HTTP **200**, `outcome=ok`, 총 **12,703.63ms**, 같은 응답 `server_utc=2026-11-30T01:22:29.092112+00:00`, Gunicorn start **01:22:22 UTC**였다. 재기동은 요청 시작 **7.784초 후**로 요청 구간 내부다. 여섯 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-009/`.
- **cloud-010 (2026-11-30):** cloud-009 이후 10:37:29 KST / 01:37:29 UTC 자연 종료와 master shutdown을 확인한 뒤 instrumented `/healthz/`를 marker `ok`로 1회 측정했다. 시작 `2026-11-30T01:38:19.223840+00:00`, HTTP **200**, `outcome=ok`, 총 **12,327.80ms**, 같은 응답 `server_utc=2026-11-30T01:38:33.789692+00:00`, Gunicorn start **01:38:31 UTC**였다. 재기동은 요청 시작 **11.776초 후**로 요청 구간 내부다. 일곱 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-010/`.
- **cloud-011 (2026-11-30):** cloud-010 이후 10:53:33 KST / 01:53:33 UTC 자연 종료와 master shutdown을 확인한 뒤 instrumented `/healthz/`를 marker `ok`로 1회 측정했다. 시작 `2026-11-30T01:54:34.887708+00:00`, HTTP **200**, `outcome=ok`, 총 **12,337.24ms**, 같은 응답 `server_utc=2026-11-30T01:54:49.525727+00:00`, Gunicorn start **01:54:42 UTC**였다. 재기동은 요청 시작 **7.112초 후**로 요청 구간 내부다. 여덟 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-011/`.
- **cloud-012 (2026-11-30):** cloud-011 이후 11:09:49 KST / 02:09:49 UTC 자연 종료와 master shutdown을 확인한 뒤 instrumented `/healthz/`를 marker `ok`로 1회 측정했다. 시작 `2026-11-30T02:10:33.545967+00:00`, HTTP **200**, `outcome=ok`, 총 **12,344.77ms**, 같은 응답 `server_utc=2026-11-30T02:10:48.249701+00:00`, Gunicorn start **02:10:41 UTC**였다. 재기동은 요청 시작 **7.454초 후**로 요청 구간 내부다. 아홉 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-012/`.
- **cloud-013 (2026-11-30):** cloud-012 이후 11:25:48 KST / 02:25:48 UTC 자연 종료와 master shutdown을 확인한 뒤 instrumented `/healthz/`를 marker `ok`로 1회 측정했다. 시작 `2026-11-30T02:26:15.607962+00:00`, HTTP **200**, `outcome=ok`, 총 **12,339.12ms**, 같은 응답 `server_utc=2026-11-30T02:26:30.371488+00:00`, Gunicorn start **02:26:23 UTC**였다. 재기동은 요청 시작 **7.392초 후**로 요청 구간 내부다. 열 번째 정식 자연 cold 표본으로 인정한다. 상세: `evidence/cloud-013/`.
- **Render 자연 cold 10회 판정:** 10개 원시 CSV의 nearest-rank p50 **12,344.77ms**, 평균 **12,286.48ms**, p95 **12,703.63ms**, 최소 **11,345.21ms**, 최대 **12,703.63ms**다. `ceil(0.95×10)=10`번째 정렬값을 p95로 사용했다. **10/10 모두 10초를 초과했으므로 01-C의 실험 제안 `cold p95 ≤ 10초`는 FAIL**이다.
- **cloud-014 (2026-11-30):** cloud-002의 Neon scale-to-zero 2회에 동일 `/readyz/` 표본 3회를 추가해 총 **5/5 HTTP 200**을 확보했다. 총 응답 nearest-rank p50 **3,221.84ms**, 평균 **2,983.54ms**, p95 **3,258.74ms**이며 DB `Server-Timing` p50 **2,970.53ms**, p95 **3,019.37ms**다. 추가 표본은 Neon System operations의 Suspend/Start compute와 상관했고 Render 15분 휴면 전에 측정해 Render cold와 분리했다. 상세: `evidence/cloud-014/`.
- **SP-01은 계속 IN_PROGRESS**: Render 자연 cold 10회와 Neon scale-to-zero 반복 5회는 완료됐지만 실제 DB 불가 상태와 01-E 잔여 검증이 남았다. 실제 Discord OAuth/가입 실패는 SP-05, 안전 제어·긴급 제거·과거 배포 URL 차단은 SP-04의 전용 검증으로 유지한다. 상세 관찰: `evidence/cloud-002/summary.md` ~ `evidence/cloud-014/summary.md`.

## aws-preflight-001 — D-003 AWS 후보 사전 점검 (2026-11-30)
- [실제 AWS 계정·비용/예산 점검, 로컬 이미지 재검증 증거](evidence/aws-preflight-001/summary.md). AWS Free Plan 89일, 글로벌 EC2 컴퓨팅/스토리지 0, 서울 EC2 시작 화면 `t3.micro` 무료 대상·Linux $0.013/h를 확인했다. 현재 예산 월 $1/실제 비용 >$0.01 알림은 있으나 **크레딧 소진 알림 실제 전달은 미검증**.
- 전용 Python 환경 pytest **6/6 PASS**, Docker 재빌드 **PASS**, 루프백 `/healthz/`·`/probe/`·`/readyz/` **각 200**, `appuser` 실행·컨테이너 정리 PASS. AWS 실제 배포·성능/Neon DB 연동 **NOT_RUN**.
- D-003 T-004 **IN_PROGRESS**: EC2 신규 자원은 크레딧을 소모하므로 생성 게이트·권한 확인 전 **BLOCKED**로 유지. Render 01-C FAIL·Neon 실제 DB 장애 및 기존 P0 안전 게이트는 그대로 유지한다.

## aws-001 — 승인된 EC2 배포·API 및 재부팅 실측 (2026-11-30)
- 사용자 승인 후 서울 리전에 `t3.micro` 1대와 **암호화 gp3 8GiB**, 퍼블릭 IPv4 1개를 실제 생성. IMDSv2 required, CPU credits standard, 인바운드는 운영 PC 단일 /32의 SSH만. 공개 API 인바운드는 없음.
- 최초 user-data의 AL2023 `curl-minimal` 패키지 충돌은 **FAIL**로 남긴다. 최소 수정 커밋 `97dd00f`의 파일 해시를 검증하고 기존 EC2에서 재실행해 `AWS_SP01_BOOTSTRAP_PASS`, Docker 비관리자·읽기 전용 컨테이너 기동 **PASS**.
- **실제 AWS 인스턴스 SSH 터널 90/90 응답 PASS**: health 30회 p95 **128.04ms**, probe 30회 p95 **152.71ms**, ready(SQLite) 30회 p95 **157.66ms**. 이 수치는 SSH 터널을 포함한 warm 요청이며 Neon DB/외부 HTTPS/Render 자연 cold와 동등 비교가 아니다.
- EC2 OS 재부팅 후 Docker 서비스·동일 컨테이너 재시작·health 200 **PASS**. 01-F는 장시간 유휴·AWS↔Neon·실제 비용과 HTTPS 비교가 남아 **IN_PROGRESS**. [원본·실패/복구·제한](evidence/aws-001/summary.md).

## aws-002 — 실제 무료 플랜·비용 경보·재접속 검증 (2026-11-30)
- Free Tier API에서 **FREE/ACTIVE**, 예상 잔여 크레딧 **USD 121.15**, Free Plan 만료 **2027-02-25 19:22 KST**를 실측했다. 개별 크레딧 만료 2027-08-25는 플랜 종료와 별개다.
- Cost Explorer 11/29~30 일별 비용 USD 0.00은 `Estimated=True`로 확정 청구 증거가 아니다. 기존 월 USD 1 예산의 `IncludeCredit=True` 때문에 크레딧 적용 후 실제 비용 0.00으로 보였다. 해당 옵션 **False** 수정 후 월 사용료 **USD 0.017**, 경보 `ALARM`, **Gmail 실제 수신(13:33:59 KST)** 확인. 월 예산·알림 >USD 0.01·수신 방식 유지.
- 기존 EC2 SSH 재접속에서 Docker `active`, 합성 컨테이너 `running`, `restart=unless-stopped`, `read-only=true`, `/healthz/` **200** 확인. EC2 재부팅 후 빌드용 임시 스왑은 비활성(0MiB)이므로 실제 앱 RAM 한계 추가 관찰 필요.
- **01-A/01-E 비용 경보 부분 PASS**, 전체 **01-F·T-004 IN_PROGRESS**: EC2/EBS/IPv4 실제 명세별 청구와 크레딧 변화, 장시간 유휴 후 첫 요청, AWS↔Neon TLS, 공개 HTTPS가 남음. [원본 관찰·경계](evidence/aws-002/summary.md).

## aws-003 — EC2 유휴·별도 Neon TLS·임시 공개 HTTPS 실측 (2026-11-30)
- **30.22분 관찰 유휴 후** 기존 AWS SSH 터널 `/healthz/` 첫 요청 **29.798ms, 200 PASS**; 이후 warm **30/30**, p95 **156.286ms**. AWS 재기동/cold로 해석하지 않음.
- 기존 Neon과 분리한 새 Singapore PostgreSQL 17 `sp01_tls_probe`에 EC2 Django 컨테이너에서 `verify-full` 클라이언트 TLS·`SELECT 1` **60/60 PASS**. 연결 생성+조회 p95 **637.024ms**(30회), 연결 재사용 조회 p95 **135.140ms**(30회).
- 제한된 합성 API 전용 임시 Cloudflare Quick Tunnel의 **외부 HTTPS 세 실행 합계 180/180 정상**: 첫 실행 `/healthz/` p95 **83.138ms**, `/probe/` p95 **75.935ms**. 본문 검증 강화 v2·독립 재현 v3 모두 60/60이며, **v2 `/probe/` 성공 응답 1개에서 21.100초 지연**을 관찰·보존했다. 무토큰 403/미허용 URL 404, TLS 인증서 검증, 실험 후 터널·프록시 종료 PASS. 안정적인 운영용 HTTPS 도메인/Discord 연동과 구분한다.
- 비용은 AWS Budgets의 월 USD 0.017 경보와 별개로 Cost Explorer의 신규 EC2/EBS/IPv4 **서비스별 실사용 요금이 아직 반영되지 않아 IN_PROGRESS**. 전체 **01-F/T-004 IN_PROGRESS**. [원본 CSV 5개·방법·실패/복구·정리 증거](evidence/aws-003/summary.md).

## aws-004 — 격리 Neon 자연 절전 복귀·세션 장애 및 AWS 비용 재조회 (2026-11-30)
- Neon 실험 전용 `codygallery-sp01-aws-tls-isolated` Singapore PG17의 Primary 컴퓨트 `SUSPENDED`를 콘솔에서 사전 확인. `verify-full`로 최초 TLS 연결+`SELECT 1` **1,087.146ms PASS**, 이후 컴퓨트 `ACTIVE` 확인. 해당 Free 컴퓨트는 5분 유휴 시 자동 중지; 설정 변경 없음.
- 연결 본인 `pg_terminate_backend(pg_backend_pid())`로 실제 세션 종료 및 `OperationalError` **EXPECTED_DISCONNECT** (559.451ms). 신규 연결 첫 시도 **489.931ms PASS**, backend PID 변경·동일 DB 확인, 이어 10회 신규 TLS 연결 **10/10 PASS**(중앙값 487.279ms, 최대 497.925ms). **기존 Neon DB/다른 세션·스키마/데이터 미변경**. [원시 13개·경계](evidence/aws-004/summary.md).
- AWS CLI에서는 서울 `t3.micro` **1대 running**, Free Plan `FREE/ACTIVE`/예상 잔여 **USD 121.15**·만료 **2027-02-25 19:22 KST** 유지. Budgets 월 실제 **USD 0.017**(크레딧 제외), Cost Explorer EC2 Compute **USD 0** 등 `Estimated=true`: 신규 EC2/EBS/IPv4 **최종 청구 분리는 아직 미확인**.
- `01-D`의 실제 **세션 단절·재연결과 자연 절전 복귀 부분 PASS**. DB 전체 장애/트랜잭션 내구성·로컬 복원 NOT_RUN, 비용/서비스 공개 게이트도 미완료. **SP-01·T-004 IN_PROGRESS**, Render 01-C 자연 cold p95 12.704초 FAIL 보존.

## aws-005 — AWS Zero-Spend 경보·리소스 과금 원인 검증 (2026-11-30)
- Gmail의 예산 실제 USD 0.02 경보는 앞선 `IncludeCredit=False` 변경으로 크레딧 차감 전 USD 0.017을 감시하면서 발동했다. AWS Bills의 EC2 `t3.micro` 0.873h×USD0.013, 퍼블릭 IPv4 0.878h×USD0.005, EBS gp3 0.011 GB-month×USD0.0912를 합산한 **약 USD 0.01674**가 해당 예산 사용액과 부합한다. AWS Bills 11월 예상 총 결제액은 **USD 0.00**, Free Plan 크레딧 적용 확인. 최종 마감 전 추정치다.
- 활성화된 **17개 리전**의 EC2/EBS/EIP/NAT 조회에서 승인된 서울 EC2 1대·EBS 1개 이외 항목 없음. 13종 이상 추가 서비스 및 글로벌 S3/Route 53 등을 조사했으며 Redshift 일부 리전은 조회 실패로 예외 남김.
- **중요 운영 수정:** `aws ce get-cost-and-usage`는 요청당 USD 0.01이 발생할 수 있어 반복 비용 조회 경로에서 제외. 이번 조사 시작 시에도 1회 호출한 이력을 남겼고 뒤늦은 반영 여부는 미확정. [세부 실제 청구 항목·조사 범위·제약](evidence/aws-005/summary.md).
- 01-A/01-E 서비스 요금 **표시 사용량 분해 PASS**, 전체 SP-01 및 T-004는 크레딧 차감 반영·월말 결산·서비스 공개 게이트 미완료로 **IN_PROGRESS** 유지.

## aws-006 — 무료 플랜·예산 보호·구독 오류 후속 (2026-11-30)
- 14:51 KST AWS Bills 재조회: **11월 예상 실제 결제 USD 0.00**, 아직 `대기 중`. Free Plan API `FREE/ACTIVE`, 잔액 기존 관찰과 동일, 2027-02-25 19:22 KST 만료 재확인. Budgets USD 0.017/알림 `ALARM`, 자동 예산 조치 **0개**.
- Redshift 서울·버지니아 `OptInRequired`, GuardDuty 서울 `SubscriptionRequiredException`을 재현해 구독 필요로 분류. 사용 중인 유료 서비스를 찾았다는 근거가 아니며 해당 서비스의 리전 전체 목록 결과는 여전히 제한된다.
- Cost Explorer 프로그램 API 추가 호출 없음. 11월 최종 결산·크레딧 반영 여부만 **IN_PROGRESS**, [후속 증거 및 제한](evidence/aws-006/summary.md). 기존 SP-01 및 T-004 상태는 유지.

## local-migrate-001 — T-005 합성 DB 이전 첫 리허설 (2026-11-30)
- 현재 개발 PC Docker에서 격리된 PostgreSQL 17 소스·대상 컨테이너를 만들어 합성 3건 `pg_dump -Fc` → `pg_restore` 수행, 원본/복원 SHA-256 일치 **PASS**. 원본 DB 중지 후 복원 대상과 연결된 합성 Django `/healthz/`, `/probe/`, `/readyz/` 3경로 **HTTP 200 PASS**, 일회용 컨테이너·네트워크 정리 확인.
- 실제 보유 이전 장비와 원본 Neon/이미지·실제 인증·외부 HTTPS/OAuth·동시 쓰기·백업 복구 정책은 **NOT_RUN**. SP-01과 T-004는 여전히 **IN_PROGRESS**, T-005는 첫 실제 리허설을 수행했으므로 **IN_PROGRESS**. [실행 증거](evidence/local-migrate-001/summary.md) · [D-004 HTTPS 후보](../../docs/DECISIONS.md).

## local-migrate-002 — 현 개발 PC 사전 점검·DB 컨테이너 교체 재시작 (2026-11-30)
- 명시적 PostgreSQL 17 이름 지정 볼륨 2개를 사용해 합성 백업·복원 3/3 및 SHA 일치 PASS, **대상 DB 컨테이너 삭제 후 동일 볼륨에서 재생성**해 동일 데이터 3/3 및 SHA 일치 PASS. 원본 DB 중지 이후 복원 DB에 연결된 Django 세 경로 HTTP 200 확인. 네트워크 비공개·호스트 포트 미공개, 새 볼륨과 네트워크 정리 PASS. 이전 리허설에서 남은 익명 볼륨 2개도 생성 시각·미사용 상태 확인 후 정리.
- 현재 개발 PC는 Windows 10 Pro, 16논리 코어·메모리 약 31.9GiB, 디스크 여유 약 129.6GiB, 유선 링크 1Gbps이며 Tailscale/Cloudflare 관련 원격 443/TCP 3/3 연결 PASS. 실제 **이전 예정 PC**와 WAN/CGNAT, Tailscale Funnel 인증·고정 HTTPS·Discord OAuth 실증은 NOT_RUN. [세부 증거](evidence/local-migrate-002/summary.md). G-003/T-005 **IN_PROGRESS**, T-006 **PLANNED**.

## funnel-local-002 — Funnel 계정 연결 전 합성 HTTPS 진입점의 루프백 검증 (2026-11-30)
- 공식 패키지 `Tailscale 1.104.7` Windows 설치 PASS, 서비스 `Running/Automatic`; tailnet 인증 `NeedsLogin`. 외부 Funnel·공개 HTTPS는 **BLOCKED_USER_AUTH**.
- 합성 Django만 처리하는 `127.0.0.1` 토큰/Host/경로 제한 프록시에서 익명 403, 틀린 경로 404, 잘못된 Host 421, 미허용 메서드 405, 정상 요청 200 등 **12/12 PASS**. 환경에 실제 DB URL이 있으면 서버를 실행하지 않으며 브라우저 공개·실제 서비스 코드는 변경하지 않았다.
- 별도 `--mode serve` 루프백 프로세스 HTTP 200 확인, 종료 후 포트 잔존 0; 기존 pytest **8/8 PASS**. 실제 TLS, OAuth Origin·CSRF·쿠키·Tailscale 정책 및 전환 후 주소 안정성은 미실행. [증거](evidence/funnel-local-002/summary.md). G-003/T-005 **IN_PROGRESS**, D-004 PROPOSED 유지.

## funnel-https-001/002 — 기기 로그인 이후 실제 Funnel 활성화 시도 (2026-11-30)
- Tailscale 장치 `Running`/online, 실제 `*.ts.net` DNS, 기존 Serve/Funnel 구성 없음 확인. 두 번 모두 합성 로컬 HTTP 200 **PASS**, 첫 공개 시도는 구성 대기 시간 초과 **FAIL**, 두 번째에서 CLI의 첫 Funnel 기능 활성화 웹 승인 요구를 확인해 **BLOCKED_USER_APPROVAL**로 분류. 실제 공개 TLS 연결 및 외부 접근은 **NOT_RUN**.
- 두 차례 모두 종료 후 Funnel/Serve 설정 `{}` 및 포트 18889 리스너 없음 **PASS**. 원본 DB·AWS·학생 정보·개인 DNS/토큰은 미변경/미기록. Windows 공식 관리자 콘솔 및 tailnet 정책 승인 필요 여부는 [실험 결과](evidence/funnel-https-002/summary.md). D-004 **PROPOSED**, G-003/T-005 **IN_PROGRESS**, SP-01 01-C Render FAIL 보존.

## funnel-https-003/004 — 실제 Funnel HTTPS/TLS·접근 제한·공개 해제 실증 (2026-11-30)
- 사용자가 `JSON editor`의 `funnel` 권한(`autogroup:member`, 전체 일반 구성원)과 DNS의 HTTPS Certificates를 활성화. HTTPS 비활성 상태에서 003은 합성 API 시작 PASS·Funnel **BLOCKED**, 이후 004는 합성 Django의 공개 HTTPS 연결/시스템 인증서·호스트명 검증/정상 200/무토큰·오토큰 403/미허용 404/POST 405/같은 HTTPS 주소에서 앱 재시작 복귀 **9/9 PASS**.
- 004 종료 후 Funnel/Serve `{}`, 포트 18889 리스너 0, 동일 Windows 클라이언트에서 종료된 HTTPS 주소 접근 `ConnectionRefusedError` **PASS**. 정책 및 HTTPS 인증서 활성화 자체는 계정에 남으며, 실제 제품 공개가 아니다. 독립 외부망 클라이언트·장기 내구성·다른 PC로 이름 이전·OAuth/CSRF는 **NOT_RUN**. [증거](evidence/funnel-https-004/summary.md). D-004 **PROPOSED**, G-003/T-005 **IN_PROGRESS** 유지, Render 자연 cold FAIL 유지.

## SP-10 연계 — Django 운영형 배포 설정 보강 (2026-11-30)
- SP-01 합성 Django 설정에 Security/CSRF/X-Frame 미들웨어, HTTPS redirect, secure cookie, 1시간 HSTS와 cloud secret 품질 검증을 추가했다. `check --deploy` 기준 `security.W005/W021`만 실제 커스텀 도메인 범위 확정 전 의도적으로 보류한다.
- SP-10 로컬 회귀에서 SP-01 **9/9 PASS**, GitHub Actions run `46438842655`의 Django 배포 설정 단계 success. 실제 운영 custom domain·비밀 저장소·HSTS preload는 **NOT_RUN**이며 [SP-10 결과](../sp-10/RESULT.md)가 해당 게이트의 기준이다.
