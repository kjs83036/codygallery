# 결정 기록
## D-001 실험 구성 (PROPOSED)
T-002: 정적 공개면과 Django probe 분리. Pages/Workers 및 Render/Koyeb/Neon 후보를 비교한다. 단일 동적 공개면은 휴면 위험 비교 대상이다. 로컬 SQLite smoke는 PostgreSQL 실측을 대체하지 않는다. SP-03/04/07 및 다른 필수 실험 후 재평가. 클라우드 검증 IN_PROGRESS.

2026-11-29 local-002: 실제 PostgreSQL OFF 및 Django OFF에도 합성 공개 링크 정상. 동일 페이지 240회 성능 기준 충족. 정적 분리 후보 유지, 공급자 최종 채택 보류. [실험 결과](../spikes/sp-01/RESULT.md).

## D-002 카드 등록 없는 무료 후보로 제한 (ACCEPTED)
2026-11-29 사용자 결정: 카드 등록이 필요한 Koyeb를 SP-01 및 초기 운영 후보에서 제외한다. Cloudflare Pages, Render Free, Neon Free만 우선 실험한다. 실제 계정 관찰 및 제한은 [정책 비교](../spikes/sp-01/POLICIES.md). D-001의 공급자 비교 범위만 변경하며 정적 분리 설계와 최종 공급자 결정은 여전히 잠정이다. 클라우드 배포/실측 IN_PROGRESS.

2026-11-29 cloud-001 업데이트: Pages 및 Render Free 실제 배포, Neon Free 준비 조회 성공. 8개 정적 브라우저 조건에서 p95 기준 통과, 활성 API/DB 조회 60/60 성공. 정적 분리 후보를 유지하되 Render Ohio↔Neon Singapore 지연 및 서버 휴면·비용·안전성 미검증으로 최종 공급자 선택 보류. [증거](../spikes/sp-01/RESULT.md).

cloud-001 후속: Render를 실제 Suspend하여 `/healthz/` 503인 상태에서도 Pages 공개 링크 10/10 정상, 수동 Resume 후 Neon 준비 조회 200 확인. 이는 D-001 정적/동적 분리의 장애 독립성에 대한 추가 증거이지만 실제 자연 휴면, DB/Discord 장애, 안전 정책 구현을 대신하지 않는다.

2026-11-29~30 cloud-002~014 업데이트: Render 자연 유휴 종료·재기동과 `/healthz/`를 상관해 정식 cold **10/10**을 완료했다. 전환 예외 1건과 fully instrumented 9건의 nearest-rank p50은 **12.345초**, 평균 **12.286초**, p95는 **12.704초**이며 10/10 모두 10초를 초과해 01-C의 실험 제안 `cold p95 ≤ 10초`는 **FAIL**이다. 시작 UTC 없는 12.44초 후보와 cloud-007의 잘못된 marker 실행은 제외한다. 정적 공개면 2초 기준과 백엔드 강제 중단 시 공개 링크 독립 동작은 기존 PASS를 유지한다. Neon scale-to-zero `/readyz/`는 **5/5** 반복에서 총 응답 p50 **3.222초**, p95 **3.259초**, DB 구간 p50 **2.971초**, p95 **3.019초**를 확인했다. 이전 Cloudflare Pages 고유 배포 URL 접근 지속도 확인했다. Render를 단일 동적 공개면으로 전제하는 안은 이 cold 목표를 충족하지 못했으며, 정적 공개면 분리 후보와 최종 공급자 선택은 SP-01 잔여 및 후속 안전 검증 뒤 재평가한다. [증거](../spikes/sp-01/RESULT.md).
