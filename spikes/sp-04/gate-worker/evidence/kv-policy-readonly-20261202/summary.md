# SP-04 D-010 Cloudflare KV 무료 정책 재조회 (2026-12-02 KST)

- Cloudflare 공식 [Workers KV 가격표](https://developers.cloudflare.com/kv/platform/pricing/) (문서 최종 갱신 2026-11-24)와 [KV 제한](https://developers.cloudflare.com/kv/platform/limits/) (문서 최종 갱신 2026-10-30)을 **읽기 전용** 확인했다.
- 공식 **Workers Free** KV 제공량은 계정 저장 1GB, 읽기 100,000/일, 쓰기 1,000/일, 삭제 1,000/일, 목록 1,000/일, 기본 namespace 1,000개다. 하루 한도를 초과하면 해당 유형의 작업은 오류로 실패한다. 동일 키 쓰기는 1초당 1회, 값 최대 25MiB다. 프런트엔드 과거 캐시나 여러 PoP의 삭제 전파 60초는 이 정책으로 입증되지 않는다.
- 대시보드·Wrangler를 통한 KV 키 목록/변경·삭제도 사용량에 반영된다. Workers Paid로 전환하면 계정 기본 구독 비용과 초과 청구가 있을 수 있으므로 **전환·결제 수단 등록·한도 상향을 진행하지 않았다**. 무료 정책의 존재는 **현재 사용자 계정의 실제 구독 상태·KV binding 생성 가능성·청구 차단을 검증했다는 뜻이 아니다**.
- Cloudflare 공식 [Workers 가격표](https://developers.cloudflare.com/workers/platform/pricing/)에는 2026-12-01부터 Workers Logs의 새 Observability 요금 정책 적용 예고가 있어, 실제 제품 로그·관측 기능도 계정별 과금 경계를 별도 확인해야 한다.

판정: **공식 공개 정책 재조회 PASS / 사용자 계정의 실제 무료 사용·쓰기·동시 삭제·청구 차단 검증 NOT_RUN / D-010 PROPOSED**.
