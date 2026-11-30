# cloud-002 자연 휴면·이전 배포 보완 증거

확인일: 2026-11-29. 이 파일은 관리 콘솔의 읽기 전용 관찰과 공개 HTTP 측정만 기록한다. 비밀값과 결제 정보는 기록하지 않는다.

## Render 자연 유휴 후보 관찰 1

- Render Events에는 22:33 수동 Suspend/Resume 기록이 있고, 그 이후 22:49 종료 시점에는 별도 수동 이벤트가 없다.
- Application Logs에서 22:49:09 Gunicorn master/worker 종료와 23:40:27 Gunicorn 재기동을 확인했다. 무료 인스턴스의 유휴 spin-down 안내와 함께 보면 자연 유휴 종료 후 첫 요청으로 재기동된 것으로 판정한다.
- 해당 첫 `/healthz/` 요청은 HTTP 200, `X-Spike: codygallery-sp01`, 경과 **12,436.95ms**였다. 이 요청은 일회성 PowerShell 계측으로 실행되어 정확한 요청 시작 UTC를 남기지 못했다. 측정값은 `render-natural-cold-observed-01.csv`, 공급자 이벤트 전사는 `provider-observations.csv`에 보존했다. 이후 정식 표본은 `measure_http.py --count 1`로 수집한다.
- 재기동 직후 `/healthz/` warm 5회는 **190.48~254.23ms**, 5/5 HTTP 200이었다. 원시값: `render-healthz-warm-after-natural-wake.csv`.
- 01-C의 실제 cold 10회 이상 기준은 아직 충족하지 못했다. 첫 관찰 **12.44초는 개별 응답시간 기준으로 10초 목표를 초과**했지만 정확한 요청 시작 UTC가 없어 정식 cold 표본에는 포함하지 않는다.

## Render 자연 유휴 후보 관찰 2

- 첫 wake 이후 마지막 `/healthz/` warm 요청은 23:42경이었다. Application Logs에서 **23:57:28 Gunicorn 종료**를 확인한 뒤 서비스 요청을 보냈다.
- `render-natural-cold-02.csv`: `2026-11-29T14:59:30.978016+00:00` 시작, HTTP 200, 총 **12,373.75ms**.
- Application Logs에는 **23:59:27 / 14:59:27 UTC Gunicorn 재기동**이 있으나 클라이언트 `started_at_utc`는 14:59:30.978016 UTC로 약 3.98초 뒤다. 현재 증거만으로 이 요청이 해당 재기동을 유발한 최초 요청이라고 단정하지 않는다.
- warm `/healthz/`의 HTTP `Date` 헤더를 로컬 UTC와 4회 비교하니 공급자 응답 시계가 약 **8.89~9.79초 뒤**로 관찰됐다. 이 차이는 3.98초 역전을 설명할 크기지만 `Date`가 Gunicorn 컨테이너 시계와 같은 출처라는 증거는 없다. 원시값은 `render-clock-skew-observations.csv`다.
- Render Free Shell은 지원되지 않아 컨테이너 `date -u` 직접 비교는 **BLOCKED**였고 유료 전환은 하지 않았다.
- cloud-003에서 `X-Spike-Server-UTC`를 실제 배포해 HTTP `Date`·앱 UTC·Gunicorn 로그가 같은 서버 시계 영역임을 검증했다. 그 결과 후보 #2는 정식 자연 cold 표본으로 승격했고, 후보 #1만 시작 UTC 부족으로 제외한다. 상세 근거는 `../cloud-003/summary.md`.

## Neon scale-to-zero 복귀 관찰 1

- Neon Monitoring > System operations에서 **22:39 Suspend compute**와 **23:42 Start compute (375ms, OK)**를 확인했다.
- Render가 이미 warm인 상태에서 DB를 사용하지 않는 `/healthz/`를 먼저 측정한 뒤 첫 `/readyz/`를 실행했다.
- `/readyz/`는 `2026-11-29T14:42:34.162802+00:00` 시작, HTTP 200, 총 **3,258.74ms**, `Server-Timing: db;dur=3019.37`이었다. System operations의 23:42 Start compute와 시간상 일치하므로 실제 scale-to-zero 복귀 표본으로 판정한다.
- 원시값: `neon-readyz-first-after-idle.csv`. 1회 표본이므로 반복 cold 통계 판정은 보류한다.

## Neon scale-to-zero 복귀 관찰 2

- Neon Monitoring > System operations에서 **23:47 Suspend compute (656ms, OK) → 23:59 Start compute (468ms, OK)**를 확인했다.
- `neon-readyz-after-idle-02.csv`: `2026-11-29T14:59:44.065176+00:00` 시작, HTTP 200, 총 **3,232.06ms**, `Server-Timing: db;dur=2970.53`.
- 두 scale-to-zero 복귀 표본은 각각 약 3.259초/3.232초이며 DB 구간은 약 3.019초/2.971초다. 표본 확대 전 장기 p95로 해석하지 않는다.

## Cloudflare Pages 이전 고유 배포 URL

- 배포 목록에서 현재 프로덕션 고유 URL과 이전 고유 URL이 동시에 노출되고, 두 URL 모두 공개 접근 가능함을 확인했다.
- 현재 배포의 `/gallery/`는 5,204B HTML, `/images/card.svg`는 167B SVG다.
- 이전 배포의 `/gallery/`와 `/images/card.svg`는 모두 5,190B `text/html`이며 SHA-256도 같았다. 최초 Windows ZIP 경로 오류가 있던 배포의 HTML fallback 상태가 고유 URL에 그대로 남아 있음을 재확인했다.
- 원시 비교: `cloudflare-deployment-history.csv`.
- 현재·이전 고유 배포 URL의 루트 응답에는 모두 `X-Robots-Tag: noindex`가 있었고, canonical `codygallery-sp01.pages.dev`에는 이 헤더가 없었다. 고유 URL의 검색엔진 색인 위험은 낮지만 직접 URL 접근은 HTTP 200으로 계속 가능하다.
- 따라서 최신 프로덕션 배포에서 항목을 제거하는 것만으로 과거 고유 배포 URL의 제거를 보장할 수 없다. 긴급 제거·원본 우회 차단 방식은 SP-04에서 별도 검증한다.

## 무료 플랜 재확인

- Render Billing: Hobby, 카드 없음, 무료 인스턴스 0.2/750시간, 서비스 1/25, 월 미청구 및 예상 비용 $0.00를 확인했다.
- Neon Organization > Billing: Free Plan $0/month, 프로젝트당 1GB 저장량, 100 compute hours, 10 branches, 비교 화면 기준 5GB network transfer를 재확인했다. Projects 표시 사용량은 **0.04 CU-hrs, Storage 0.03GB, History 0.01GB, Network transfer 0GB**, 프로젝트 저장량 32.01MB였다. 지표는 최대 1시간 지연될 수 있다는 화면 안내가 있다. 유료 옵션은 선택하지 않았다.

## 남은 항목

- Render 자연 유휴 cold: cloud-003 보강 후 정식 시리즈 1/10. 동일 계측으로 9개 이상 추가 표본 필요.
- Neon scale-to-zero: 2회 관찰 확보. 반복 통계에는 추가 표본 필요.
- 실제 Neon 강제 장애: 기존 `codygallery` 프로젝트가 실험 전용인지 확정되지 않아 이번 관찰에서는 상태 변경하지 않았다.
- Discord 실패: SP-01 합성 앱에 Discord 구현이 없고 기술 검증 계획상 실제 OAuth/가입 실패는 SP-05에서 수행한다.
- 안전 제어·긴급 제거·과거 고유 URL 차단: SP-04에서 수행한다.
