# aws-006 — Zero-Spend 경고 후속 점검과 비용 보호 상태 확인

- 관찰일: 2026-11-30 KST (청구서 새로고침 시각 14:51:15).
- 대상: T-004 / SP-01 01-A·01-E. 연결된 Gmail·기존 `aws-005` 근거·로그인된 AWS Bills/Credits 화면과 CloudShell 조회 전용 명령. Cost Explorer API **추가 호출 없음**.
- 계정 ID·공인 IP·크레딧 ID·잔액 상세·인증 정보는 저장소에 기록하지 않는다. 유료 자원·서비스 가입·삭제·예산 수정 없음.

## 확인된 실제 상태

| 관찰 | 2026-11-30 후속 결과 | 판정 |
|---|---|---|
| AWS Billing > Bills, 11월 | 14:51:15 KST 새로고침, 결제 상태 `대기 중`, 예상 청구 합계 **USD 0.00**. 무료 플랜 크레딧 충당 안내 유지 | **PASS (현재 예상액)**; 최종 결산 아님 |
| Billing > Credits, 새로고침 | 크레딧 잔액과 사용량이 기존 관찰과 동일. 월말 반영 지연 경고 표시 (정확한 잔액은 계정 화면에서 확인) | **PASS (조회)**, 실제 신규 차감 변화 **미반영** |
| Free Tier `get-account-plan-state` | `accountPlanType=FREE`, `accountPlanStatus=ACTIVE`, 잔액 수치 기존 관찰과 동일, 만료 **2027-02-25T10:22:09Z** (19:22 KST) | **PASS** |
| Budgets 예산 조회 | `My Zero-Spend Budget` 월 USD 1.00, `IncludeCredit=False`, 실제 USD 0.017, 업데이트 시각 2026-11-30T04:42:44Z | **PASS (기존 집계 확인)** |
| Budgets 통지 상태 | `ACTUAL GREATER_THAN 0.01 ABSOLUTE_VALUE ALARM`, Gmail 새 경고 추가 수신 없음 | **PASS** |
| `describe-budget-actions-for-budget` | 등록된 자동 예산 조치 **0개** | **PASS (설정 조회)**; 경고 자체가 자동 중지는 아님 |
| EC2 서울 | `t3.micro running`, 공개 IPv4 연결 상태. 신규 배포나 변경 없음 | **PASS (현상 유지)** |

## 기존 조사에서 남은 서비스 조회 오류 재분류

- Redshift `describe-clusters`는 미국 버지니아 `us-east-1`과 서울 `ap-northeast-2` 모두 **`OptInRequired`**, 메시지는 서비스 구독 필요. 이전 aws-005의 여러 리전 `ClientError`는 적어도 두 개 리전에서 동일한 구독 필요 오류로 재현. **서비스 미가입/비활성 가능성이 높음**. 전체 리전의 리소스 0을 API 응답으로 확정할 수 없으므로 조회 결과는 `BLOCKED_SUBSCRIPTION`으로 기록한다. 서비스 활성화나 구독 신청은 하지 않았다.
- GuardDuty 서울 `list-detectors`는 **`SubscriptionRequiredException`**으로 구독 필요. 활성 탐지기 수는 확정되지 않았지만, 해당 오류만으로 과금 중이라는 뜻은 아니다. 조회는 `BLOCKED_SUBSCRIPTION`.
- `aws-005`의 17개 활성 리전 EC2/EBS/EIP/NAT, RDS/LB 등 이미 성공한 인벤토리는 그대로 기준으로 삼는다. 무의미한 광역 재호출로 신규 과금이 생기지 않도록 반복하지 않았다.

## 비용 모델과 남은 차단 요소

- 지금 관찰된 자원 1대만 계속 실행한다는 **가정** 하에, AWS Bills 단가 EC2 USD 0.013/h + IPv4 USD 0.005/h + gp3 8GiB × USD 0.0912/GB-month의 단순 추정은 하루 약 **USD 0.456**, 89일 약 **USD 40.61**이다. EBS 월을 30일로 가정하고 트래픽·CPU·스냅샷·세금·기타 서비스·할인/크레딧 적용 여부를 제외했으므로 상한이나 최종 청구 예측이 아니다.
- AWS Free Plan 만료는 **2027-02-25 19:22 KST**로 실측. 보유 로컬 컴퓨터로의 이전 목표 **2027-02-11 이전** 유지. AWS 공식 약관상 Free Plan 기간은 6개월 또는 크레딧 소진 중 먼저 도래하는 시점에 끝난다: https://aws.amazon.com/free/terms/
- Cost Explorer **프로그램 API**는 페이지 요청당 USD 0.01 요금이 발생할 수 있다. 이번 실행에서는 **호출하지 않았다**. 코드/자동 스크립트에서도 해당 API 호출은 발견되지 않았고 과거 확인은 일회성 CloudShell 명령이었다. 관련 자료: https://docs.aws.amazon.com/cost-management/latest/userguide/ce-what-is.html
- **미완료/IN_PROGRESS:** 11월 청구서 최종 확정, 새 EC2 사용분 및 Cost Explorer API 자체 호출료가 크레딧으로 얼마나 차감됐는지 분리, 이후 누적 증가의 확정 시계열. AWS가 청구 기간 종료 전 아직 `Pending`으로 표시하므로 동일 시점에서 결론을 강제로 내릴 수 없다.
- **다음 확인 경로:** 청구서 결제 상태가 더 이상 `대기 중`이 아니고 크레딧 집계가 갱신되면 AWS Bills의 서비스별 항목 + Credits 화면을 비교한다. API로 조회하거나 사용량을 만들기 위한 추가 자원을 생성하지 않는다.
