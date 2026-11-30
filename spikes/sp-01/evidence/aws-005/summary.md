# aws-005 — Zero-Spend Budget 경보 원인 및 AWS 과금 리소스 조사

- 관찰일: 2026-11-30 KST. 목표: T-004 / SP-01 01-A·01-E·01-F.
- 범위: 연결된 Gmail 경보 본문, 기존 aws-001~004 증거, 로그인된 AWS Billing > Bills/Credits 실제 화면 및 CloudShell의 조회 전용 API. 계정 번호·공인 IP·크레딧 ID·연결 비밀값은 기록하지 않는다.
- AWS 서비스 생성·종료·플랜 전환·예산 변경은 수행하지 않았다.

## 경보 발생과 비용 원천

1. Gmail 원문: 기존 `My Zero-Spend Budget` 월 COST 예산 USD 1, `ACTUAL > USD 0.01`, 2026-11-30 13:33:59 KST에 `ACTUAL Amount USD 0.02` 알림 수신. 앞선 aws-002에서 비용 계산 옵션 `IncludeCredit=True`를 `False`로 바꾸자 ActualSpend **USD 0.017**이 드러나 `ALARM`으로 변경됐다. **예산 계산 옵션 변경이 알림 발동의 직접 원인**이며, 서버 자체를 새로 유료 플랜으로 바꾼 것은 아니다.
2. AWS Bills 2026-11-30 14:37 KST 새로고침 화면에서 결제 기간 2026-11-01~30, Free Plan 계정의 **예상 청구 합계 USD 0.00**과 무료 크레딧 충당 안내를 확인했다. 청구 마감 전 `Pending`이며 당일 사용량 집계가 지연될 수 있다.
3. Bills > 서비스별 요금 > 모두 확장한 원시 UI 수치:

   | 서울 리전 항목 | 표시 사용량 | 표시 단가 | 사용량 × 단가의 계산값 |
   |---|---:|---:|---:|
   | EC2 Linux `t3.micro` | 0.873 h | USD 0.013/h | USD 0.011349 |
   | 사용 중 퍼블릭 IPv4 | 0.878 h | USD 0.005/h | USD 0.004390 |
   | EBS gp3 | 0.011 GB-month | USD 0.0912/GB-month | USD 0.0010032 |
   | **계산 합계** | | | **USD 0.0167422** |

   사용량 표시값을 바탕으로 계산한 **근사치**는 Budgets의 USD 0.017과 소수 셋째 자리에서 일치한다. 실제 청구서에서 EC2 리전 비용은 USD 0.01, `AWS Free Tier` 크레딧은 (USD 0.01)로 표시되어 EC2 항목 순요금 USD 0.00. 항목별 표시 반올림과 결산 지연 때문에 해당 합산을 확정 청구액으로 취급하지 않는다.
4. 추가 Bills 사용 항목: KMS 서울 11 Requests는 글로벌 무료 요청 구간으로 USD 0.00, Glue Data Catalog 서울/시드니/버지니아 약 57~58 Requests씩 USD 0.00, S3 소량 LIST/PUT Requests USD 0.00, 데이터 전송 USD 0.00. Bills 화면에는 청구 가능한 별도의 Cost Explorer API 명세가 **아직 나타나지 않았다**.
5. AWS Cost Explorer **프로그램 API** `GetCostAndUsage`는 페이지 단위 요청당 USD 0.01 요금이 적용될 수 있음을 공식 문서에서 확인했다. 과거 aws-002~004에서 반복 사용했고 **이번 조사 초반에도 1회 호출했다**. 이 요청의 나중 요금 반영 가능성을 별도 추적해야 한다. **추가 CE API 호출 중단**. 이후 무료 Billing > Bills 화면으로 조회할 것. 출처: https://docs.aws.amazon.com/cost-management/latest/userguide/ce-what-is.html

## 실제 클라우드 리소스 인벤토리

- 계정이 활성화한 **17개 리전**에서 EC2 인스턴스·EBS 볼륨·Elastic IP·NAT Gateway를 읽기 전용 스캔: **서울만 EC2 1개 / EBS 1개 / EIP 0 / NAT 0**, 기타 16개 리전 모두 네 항목 0. 서울 EC2는 `t3.micro running`, gp3 8GiB 암호화 `in-use`.
- 17개 리전에 대해 ELBv2·Classic ELB·RDS 인스턴스/클러스터·EFS·Lambda·ECS·EKS·DynamoDB·ElastiCache·OpenSearch·CloudTrail Trail·CloudWatch Log Group을 조회: 인벤토리에 잡힌 항목 없음. **Redshift 조회는 일부 리전에서 ClientError로 불완전**하므로 Redshift 전 리전 0이라고 단정하지 않는다.
- 별도 확인: 계정 S3 버킷 0, Route 53 호스팅 영역 0, CloudFront 조회 결과 배포 수 미표시(`None`), 서울 리전 자체 EBS 스냅샷 0, RDS/ELB/EFS/Lambda/ECS/EKS 0.
- 서울 AWS Config Recorder 0, CloudWatch Metric Alarm 0, Secrets Manager Secret 0. GuardDuty `ListDetectors`는 `SubscriptionRequiredException`을 반환하므로 상태 상세 조회는 **BLOCKED**. 비용 발생 증거로 해석하지 않는다.
- 기존 aws-001의 CPU credit `standard`, IMDSv2 required, 보안 그룹 SSH /32 제한, Docker 루프백 API 조건은 변경하지 않았다.

## 판단·제약·후속 조치

- **경고 발동 원인 확인:** 크레딧 적용 전 기준으로 예산을 수정했고, 합성 EC2 + IPv4 + EBS 실제 유효 사용량이 관찰됐다. 0.017의 주요 내역은 관찰 사용량·단가 계산으로 설명된다.
- **결제 상태 확인:** Bills 예상 총 청구 USD 0.00 및 Free Plan 크레딧 적용. 최종 결산은 아직 미완료. 크레딧 화면은 월말과 익월 초 최신 사용량이 누락될 수 있음을 안내한다.
- **미확정:** 이번 및 기존 Cost Explorer API 호출 요금이 최종 청구에 반영되는지, 실제 크레딧 차감 변화, Redshift 접근 오류가 난 리전과 열람하지 않은 모든 AWS 서비스의 전체 계정 자산 여부. `AWS 모든 서비스에 추가 과금 요소가 0`이라고 증명하지 않았다.
- **추가 리소스/설정 변경 없음.** 예산 경보는 서버를 자동으로 중지하지 않는다. 월말 결산 이후 AWS Bills와 크레딧 대시보드에서 서비스별 비용·실제 차감만 재확인한다. 재확인 시 Cost Explorer 유료 API를 재호출하지 않는다.
