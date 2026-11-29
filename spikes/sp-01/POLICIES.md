# SP-01 공식 정책 예비 조사
확인일 2026-11-29. 공개 정책과 실제 계정 화면을 구분하여 기록한다. 카드 등록 없이 무료 이용 가능한 후보만 실험한다. 01-A 부분 진행.
| 후보 | 문서에서 확인된 조건 | 상태 |
|---|---|---|
| Cloudflare Pages | 월 500 빌드 | 우선 후보 |
| Workers Free | 일 100000 요청, 호출당 CPU 10ms | 보조 후보 |
| Render Free | 15분 유휴, 월 750 인스턴스 시간 | 우선 백엔드 후보 |
| Koyeb Free | 60분 유휴, 0.1 vCPU/512MB | 제외: 사용자 확인 결과 카드 등록 필요 |
| Neon Free | 프로젝트당 1GB, 월 100 CU-hours | DB 후보 |
공식 출처:
- https://developers.cloudflare.com/pages/platform/limits/
- https://developers.cloudflare.com/workers/platform/pricing/
- https://render.com/docs/free
- https://www.koyeb.com/docs/run-and-scale/scale-to-zero
- https://www.koyeb.com/docs/faqs/pricing
- https://neon.com/blog/neon-free-plan-1-gb-per-project
- https://neon.com/blog/why-we-no-longer-lock-premium-features
비용 모델: 방문 50/200/1000회/일 × 실제 페이지 전송량 × 30일, 변경 5/20/100회/일 × 발행량, DB CU × 활성시간, 객체 및 백업 보존량. 합성 CDN 전송량 실측 및 기본·성장 시나리오 계산은 cloud-001에서 수행. 실제 이미지·캐시 적중·격리·스케줄·이용 조건·초과 대응 경로 미검증으로 01-E 부분 완료. 과금 위험 미확인 자원은 생성 보류.

## 실제 계정 관찰 (2026-11-29)
Edge 관리 콘솔에서 읽기 전용으로 확인했다. 결제 정보 및 계정 식별값은 기록하지 않는다.
- Cloudflare: 설정 > 청구 > 구독. Workers Free 활성, 유료 구독 표시 없음, 등록된 결제 수단 없음. Pages `codygallery-sp01` 실제 배포 및 합성 5개 경로 HTTP 200/원본 해시 일치 확인(cloud-001).
- Render: 최초 Workspace > Billing 확인 시 Hobby, 카드 없음, 무료 인스턴스 0/750시간, 전송량 0/5GB, 파이프라인 0/500분, 서비스 0/25. **실제 Free 서비스 배포 및 중단·복구 실험 이후** 다시 조회하여 Hobby, No card on file, 무료 인스턴스 **0.2/750시간**, 서비스 **1/25**, 포함 대역폭 **0/5GB**(화면 반올림), 월 미청구/예상 비용 모두 **$0.00** 확인. 월 한도 초과 시 자동 과금·중단 동작은 별도 미검증.
- Neon: Organization > Billing. Free Plan $0/month, 프로젝트당 저장량 1GB, 자동 확장 최대 2 CU, 100 compute hours(화면 표시), 브랜치 10개, 전송량 5GB(한도 비교 화면). Projects에서 기존 codygallery, AWS 싱가포르, 표시 사용량 0 확인. 결제수단 등록 여부 자체는 별도 미확인; 유료 옵션은 선택하지 않았다. 기존 프로젝트의 실험 전용 여부 확인 필요.
- Koyeb: 공개 가격표에서 사용량 기반 과금 안내 확인. 사용자가 카드 등록이 필요하다고 확인하여 제외 결정. 실제 구독/카드 상태를 독립 검증한 것은 아니다.
- 배포 직전 가격·인스턴스 선택 화면에서 무료/카드 불필요 조건을 재확인한다. 유료 전환, 카드 등록, 유료 자원, 한도 상향은 제외한다.
