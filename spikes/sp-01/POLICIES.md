# SP-01 공식 정책 예비 조사
확인일 2026-11-29, 최신 공개 문서 재확인 2026-11-30. 공개 정책과 실제 계정 화면을 구분하여 기록한다. 카드 등록 없이 무료 이용 가능한 후보만 실험한다. 01-A 부분 진행.
| 후보 | 문서에서 확인된 조건 | 상태 |
|---|---|---|
| Cloudflare Pages | Free 월 500 빌드. 배포는 30일 보존하며 최근 100개와 현재 production은 계속 보존. 고유 배포 URL은 해당 배포 삭제 시 중단 | 우선 후보 |
| Workers Free | 일 100000 요청, 호출당 CPU 10ms | 보조 후보 |
| Render Free | 15분 무트래픽 유휴 시 spin-down, 월 750 인스턴스 시간. 결제수단 없이 포함 대역폭 소진 시 Free 서비스 중단, 빌드 파이프라인 소진 시 새 빌드 중단 | 우선 백엔드 후보 |
| Koyeb Free | 60분 유휴, 0.1 vCPU/512MB | 제외: 사용자 확인 결과 카드 등록 필요 |
| Neon Free | 프로젝트당 1GB, 월 100 CU-hours, 계정 화면 기준 5GB network transfer | DB 후보 |
| AWS EC2 (D-003) | 사용자 6개월 Free Plan 잔여 89일(2026-11-30 관찰), `t3.micro`/ `t3.small` 적격 대상 후보. EC2·EBS·IPv4·전송·T3 CPU 크레딧은 기간 내 크레딧 소모 및 별도 제한 확인 필요 | 승인된 `t3.micro` 합성 앱 1대 배포·재부팅 복귀 PASS; 실제 청구/전체 한도 미완료 |
공식 출처:
- https://developers.cloudflare.com/pages/platform/limits/
- https://developers.cloudflare.com/pages/configuration/preview-deployments/
- https://developers.cloudflare.com/workers/platform/pricing/
- https://render.com/docs/free
- https://www.koyeb.com/docs/run-and-scale/scale-to-zero
- https://www.koyeb.com/docs/faqs/pricing
- https://neon.com/blog/neon-free-plan-1-gb-per-project
- https://neon.com/blog/why-we-no-longer-lock-premium-features
- https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html
- https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html
- https://aws.amazon.com/vpc/pricing/
비용 모델: 방문 50/200/1000회/일 × 실제 페이지 전송량 × 30일, 변경 5/20/100회/일 × 발행량, DB CU × 활성시간, 객체 및 백업 보존량. 합성 CDN 전송량 실측 및 기본·성장 시나리오 계산은 cloud-001에서 수행. cloud-002에서 Pages 과거 고유 배포 유지와 Render의 결제수단 없는 한도 초과 정책을 공식 문서와 실제 계정 상태로 교차 확인했다. 실제 이미지·캐시 적중·격리·스케줄 및 한도 도달 실증은 미완료로 01-E 부분 완료. 과금 위험 미확인 자원은 생성 보류.

## 실제 계정 관찰 (2026-11-29)
Edge 관리 콘솔에서 읽기 전용으로 확인했다. 결제 정보 및 계정 식별값은 기록하지 않는다.
- Cloudflare: 설정 > 청구 > 구독. Workers Free 활성, 유료 구독 표시 없음, 등록된 결제 수단 없음. Pages `codygallery-sp01` 실제 배포 및 합성 5개 경로 HTTP 200/원본 해시 일치 확인(cloud-001).
  cloud-002에서 현재·이전 고유 Pages 배포 URL이 동시에 접근 가능함을 실측했다. 두 고유 URL 모두 `X-Robots-Tag: noindex`였지만 직접 접근은 HTTP 200이었다. 공식 문서는 배포가 삭제될 때 고유 URL이 중단되고, 30일 보존 규칙과 별도로 최근 100개 및 현재 production을 계속 보존한다고 명시한다. 실제 삭제는 SP-04 긴급 제거 실험에서 수행한다.
- Render: 최초 Workspace > Billing 확인 시 Hobby, 카드 없음, 무료 인스턴스 0/750시간, 전송량 0/5GB, 파이프라인 0/500분, 서비스 0/25. **실제 Free 서비스 배포 및 중단·복구 실험 이후** 다시 조회하여 Hobby, No card on file, 무료 인스턴스 **0.2/750시간**, 서비스 **1/25**, 포함 대역폭 **0/5GB**(화면 반올림), 월 미청구/예상 비용 모두 **$0.00** 확인. 월 한도 초과 시 자동 과금·중단 동작은 별도 미검증.
  공식 Free 문서는 15분 무트래픽 후 spin-down, 750시간/월을 명시한다. 결제수단이 없을 때 포함 outbound bandwidth를 소진하면 Free 서비스가 해당 월 동안 중단되고, build pipeline을 소진하면 새 빌드가 해당 월 동안 비활성화된다고 명시한다. 실제 한도 도달 동작은 실험하지 않았다.
- Neon: Organization > Billing. Free Plan $0/month, 프로젝트당 저장량 1GB, 자동 확장 최대 2 CU, 100 compute hours(화면 표시), 브랜치 10개, 전송량 5GB(한도 비교 화면). Projects에서 기존 codygallery, AWS 싱가포르를 확인했고 cloud-002 시점 표시 사용량은 **0.04 CU-hrs, Storage 0.03GB, History 0.01GB, Network transfer 0GB**, 프로젝트 저장량 32.01MB였다. 화면은 사용량 지표가 최대 1시간 지연되고 비활성 프로젝트에서는 갱신되지 않을 수 있다고 안내한다. 결제수단 등록 여부 자체는 별도 미확인; 유료 옵션은 선택하지 않았다. 기존 프로젝트의 실험 전용 여부 확인 필요.
- Koyeb: 공개 가격표에서 사용량 기반 과금 안내 확인. 사용자가 카드 등록이 필요하다고 확인하여 제외 결정. 실제 구독/카드 상태를 독립 검증한 것은 아니다.
- 배포 직전 가격·인스턴스 선택 화면에서 무료/카드 불필요 조건을 재확인한다. 유료 전환, 카드 등록, 유료 자원, 한도 상향은 제외한다.

## 공개 문서 재확인 (2026-11-30)
- Cloudflare Pages 공식 Limits 문서는 Free **월 500 builds**, 배포 **30일 보존**, 최근 **100개 + 현재 production** 상시 보존 규칙을 계속 명시한다.
- Render Free 공식 문서는 **15분 무트래픽 후 spin-down**, **월 750 Free instance hours**, 결제수단이 없을 때 포함 outbound bandwidth 소진 시 해당 월 Free 서비스 중단 및 build pipeline 소진 시 새 빌드 중단을 계속 명시한다. 문서의 일반 안내는 재기동에 약 1분이 걸릴 수 있다고 설명하며, 이번 실제 서비스의 10회 측정값은 별도 실측 결과로 유지한다.
- Neon의 2026-11 현재 공식 안내는 Free에서 프로젝트당 **월 100 CU-hours**, **1GB database storage**를 제공한다고 명시한다. 계정 화면에서 관찰한 branch/network 한도와 실제 사용량은 위 실제 계정 관찰 값을 별도 증거로 유지한다.

## D-003 AWS 후보 계정 확인 (2026-11-30)
- 실제 로그인 콘솔에서 **6개월 Free Plan, 89일 잔여**, 전 리전 EC2 Global View 집계 컴퓨팅/스토리지 0개, 서울 EC2 생성 화면 `t3.micro` Free tier eligible 및 Linux **$0.013/h**를 확인했다. AWS Global View에 보인 네트워크·보안 기본 리소스는 별도. 신규 EC2 생성은 수행하지 않았다.
- Budgets의 기존 월 **$1** 예산은 실제 비용 **>$0.01** 알림, `Active (legacy)` 수신자를 포함하지만 **크레딧 잔액 하락 알림 및 실제 발송 여부를 대체하지 않는다**. 적격 인스턴스라고 해서 EBS·퍼블릭 IPv4·CPU 초과 크레딧·데이터 전송이 공짜인 것은 아니다.
- 가격 예비 계산/콘솔 근거 및 로컬 앱 테스트는 [aws-preflight-001](evidence/aws-preflight-001/summary.md)에 분리 보존한다. 비용이나 배포를 완료 판정하지 않는다.

2026-11-30 사용자 승인 후 [aws-001 실제 EC2 배포·계측](evidence/aws-001/summary.md)을 수행했다. 현재 1대의 CPU standard/암호화 gp3/인바운드 제한을 실측했지만 신규 사용량의 Billing·크레딧 차감·알림 실수신은 공급자 반영 후 재조회가 필요하다. 기존 예비 계산은 실제 청구 금액이 아니다.

2026-11-30 [aws-002 비용 후속](evidence/aws-002/summary.md): Free Plan `FREE/ACTIVE`, 잔여 크레딧 USD 121.15, 만료 2027-02-25 19:22 KST를 AWS API에서 실측. Credits 화면 가용 USD 121.17, 예상 잔여 USD 121.15. 월 USD 1 비용 예산 `IncludeCredit=True`가 사용료를 상쇄하고 있어 **False**로 수정 후 월 실제 비용 USD 0.017, 경보 `ALARM`, 이메일 **실수신 PASS**. Cost Explorer의 최근 이틀 USD 0은 잠정치이며 EC2/EBS/IPv4 세부 청구와 잔액 차감 변화는 추가 확인이 필요하다.

2026-11-30 [aws-005 경보 비용 조사](evidence/aws-005/summary.md): Bills 세부 사용량·단가의 EC2+IPv4+EBS 합계 약 USD 0.01674가 경보 USD 0.017과 부합하며 크레딧 적용 후 예상 결제액 USD 0.00. **Cost Explorer `GetCostAndUsage` 프로그램 API는 요청당 USD 0.01 과금 가능하므로 비용 조사 목적으로 다시 호출하지 않는다.** 기존 조회 및 이번 조사 1회 호출의 지연 청구 여부는 최종 청구서에서 확인한다. 청구 대시보드 무료 화면으로 관찰하며 월말 결산 전 수치는 확정 결제로 기록하지 않는다.
