# SP-01 공식 정책 예비 조사
확인일 2026-11-29. 계정별 실제 플랜과 자동 과금 여부 미확인. 01-A 부분 진행.
| 후보 | 문서에서 확인된 조건 | 상태 |
|---|---|---|
| Cloudflare Pages | 월 500 빌드 | 우선 후보 |
| Workers Free | 일 100000 요청, 호출당 CPU 10ms | 보조 후보 |
| Render Free | 15분 유휴, 월 750 인스턴스 시간 | 비교 후보 |
| Koyeb Free | 60분 유휴, 0.1 vCPU/512MB | 과금 조건 확인 후 비교 |
| Neon Free | 프로젝트당 1GB, 월 100 CU-hours | DB 후보 |
공식 출처:
- https://developers.cloudflare.com/pages/platform/limits/
- https://developers.cloudflare.com/workers/platform/pricing/
- https://render.com/docs/free
- https://www.koyeb.com/docs/run-and-scale/scale-to-zero
- https://www.koyeb.com/docs/faqs/pricing
- https://neon.com/blog/neon-free-plan-1-gb-per-project
- https://neon.com/blog/why-we-no-longer-lock-premium-features
비용 모델: 방문 50/200/1000회/일 × 실제 페이지 전송량 × 30일, 변경 5/20/100회/일 × 발행량, DB CU × 활성시간, 객체 및 백업 보존량. 이미지와 실측 전송량·캐시 적중·격리·스케줄·이용 조건·초과 대응 경로 미검증. 자동 과금 위험 미확인 자원은 생성 보류. 01-E 미완료.
