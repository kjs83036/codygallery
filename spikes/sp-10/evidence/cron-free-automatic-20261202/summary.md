# SP-10 10-D — Cloudflare 무료 Cron 실제 호출·DO 저장소 및 pending 검토 후보 (2026-12-02 KST)

## 기존 합성 Worker 원격 읽기 전용 실측

- 관측: **2026-12-02 12:28 KST**, 소유자의 로그인된 Cloudflare 대시보드 `Workers 및 Pages > cg-sp10-synthetic-cron-probe > 메트릭` 및 `Durable Objects > AlarmState > Metrics`. 실측 대상은 [기존 승인형 배포](../cron-free-remote-deploy-20261202/summary.md)의 버전 `0e29303a`; 추가 배포·수동 Scheduled 호출·대상 Pages 수정·알림 송신 없이 읽었다.
- Worker 최근 24시간 **호출 3회**, `codygallery-sp10-20261130a.pages.dev` 호스트로 향한 **2xx 하위 요청 6회**, 전체 하위 요청 **9회**, Worker 오류 **0회**, 표시 CPU 시간 **2ms**. 버전 트래픽 100%, 오류율 0%, CPU 시간 중앙값 1.87ms. 공개 URL/라우트는 **0**, 예약 트리거 `17,47 * * * *` 한 개다.
- 같은 배포에 연결된 Durable Object `AlarmState`의 최근 24시간 **HTTP 요청 3회/성공 3회/오류 0회**, 저장소 작업 **5회(읽기 2행·쓰기 3행)**, 총 저장소 약 **12.29kB**, DO CPU 중앙값 **0.68ms**, 청구 가능 기간 표시 **0.01 GB-sec**. 저장소가 실제 Worker 호출과 연결되고 반복 접근됐다는 독립 계정 UI 증거다.
- **판정:** `PASS_CRON_INVOCATIONS_3`, `PASS_REMOTE_DO_IO`; 배포 시점의 `NOT_OBSERVED`는 당시 사실로 보존한다. 두 번의 합성 HTTPS 조회가 실제 예약 실행에서 성공한 정황이지만, 개별 호출 시각/요청 본문/원장 값의 내용과 ACK 기록은 UI 메트릭만으로 확인되지 않는다. DO `monitor-state` 행 직접 조회·프로세스 재기동 전후 상태 대조 **NOT_RUN**.
- 현재 Workers Free 요금제는 [기존 계정 읽기](../cloudflare-free-account-20261202/summary.md)에서 확인했다. 표시된 소량 호출·CPU·DO 작업은 무료 상한보다 적지만 월간 청구·다른 리소스 합산·장기 예약 누락은 이번 읽기만으로 입증하지 못했다. GitHub 자체 `schedule` 발화는 여전히 별도 **NOT_OBSERVED**다.

## 수동 검토 복구 후보 — 로컬 구현만

- `cron-worker/src/monitor.mjs`의 `reconcilePending`과 `AlarmState.reconcileReviewedPending` 내부 RPC 후보: 기존 `pending`의 정확한 시각·목표 상태를 대조한 뒤, 운영자 ID·검토 시각과 **Discord에 실제 전달된 메시지 ID** 또는 **수동으로 장애 조치했다는 명시적 확인**을 남기고 상태를 해소한다. 불확정 메시지 자동 재발송은 허용하지 않는다.
- 상태와 최근 검토 이력 최대 20개를 동일 `monitor-state` 값으로 저장한다. 다른 사건, 잘못된 메시지 ID, 조치 미확인, 이미 해소된 사건은 거부한다. 재검토 진입점은 비공개 DO RPC 클래스에만 정의했고 공개 `fetch`/도메인/라우트는 추가하지 않았다. **안전한 관리 호출자·승인/인증 계약은 아직 없으므로 원격에서 수동 복구를 실행하지 않았다.**
- Node 회귀 **19/19 PASS**(기존 16 + 신규 3), `python spikes/sp-10/verify_free_cron_config.py` **PASS**, Wrangler **4.170.0 `deploy --dry-run` PASS**, 번들 9.96KiB·DO 바인딩 확인. 먼저 실행한 직접 `wrangler` 명령은 현재 셸 PATH에 없어 실패했고 `npx --yes wrangler@4.170.0`로 빌드만 다시 수행했다. 사용자 계정 토큰·웹훅 값을 출력하지 않았다.
- 이번 코드 변경의 실제 Cloudflare 배포·원격 pending 모의 실패/복구·Discord 장애/복구 ACK·별도 불변 감사 원장 **NOT_RUN**. 이전 원격 버전은 계속 실행한다. SP-10 **IN_PROGRESS**, D-012 **PROPOSED**, 운영용 감시 채택 보류.
