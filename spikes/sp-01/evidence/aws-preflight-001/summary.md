# aws-preflight-001 — AWS 계정·비용·실행 이미지 사전 점검

- 확인일: 2026-11-30 KST, 기준 Git HEAD: `b80cde306299c83e32ea3ab3957024e387ddbd1e`.
- 범위: Edge에서 **읽기 전용** AWS 콘솔 확인, 공식 가격/무료 정책 조사, 기존 SP-01 Docker 앱의 로컬 재검증. AWS EC2 생성·네트워크/예산 설정 변경·계정 유료 전환은 **NOT_RUN**.
- 사용자 결정: [D-003](../../../../docs/DECISIONS.md), 실행계획: [AWS_TO_LOCAL_PLAN](../../../../docs/AWS_TO_LOCAL_PLAN.md).

## 계정·기존 자원 확인 (실제 콘솔 관찰)

| 화면 | 관찰 | 의미·한계 |
|---|---|---|
| Billing Home | 6개월 **Free Plan 활성**, **89일 잔여**; 예산/비용 이상 탐지 모니터 각 1개 활성 | 무료 만료는 크레딧 자체 만료일보다 빠름. 계정 번호·잔액 미기록 |
| Credits | 활성 크레딧 3개가 존재, Free Tier 및 탐색 작업 보상 크레딧 포함 | 크레딧이 있어도 Free Plan 만료 시 운영 중단 가능. 잔액·고유 ID 비공개 |
| EC2 Instances, Seoul | **인스턴스 없음** | 서울 리전 실측; 인스턴스 생성/가동 전 |
| AWS Global View > Region explorer | 조회 완료 후 **컴퓨팅 0, 스토리지 0, 네트워킹 89, 보안 18** | EC2 Global View가 집계하는 유형/리전 대상. 네트워크/보안 기본 리소스 존재; AWS 전체 서비스 리소스 0이라는 뜻은 아님 |
| Billing > Free Tier | 이번 달 추적 중 **2개 오퍼**(KMS 요청, Glue 데이터 카탈로그 요청), 초과 **0/2** | EC2 이용 실적은 아직 없음. 그 외 모든 서비스 소비/청구를 대체하지 않음 |
| AWS Budgets > My Zero-Spend Budget | 월 **$1 예산**, 실제 비용 **>$0.01** 알림, 수신자는 `Active (legacy)`; 화면에 `0/1 email verified`도 표시 | **경보 전달/크레딧 소진 탐지 NOT_RUN**. 예산은 과금/크레딧 사용을 중단시키는 hard cap이 아님 |
| EC2 Launch Instances, Seoul | Amazon Linux 2023 x86 AMI, 기본 선택 `t3.micro` **Free tier eligible**, Linux on-demand **$0.013/h** 표기 | 설정 확인만 수행; 인스턴스 실행 버튼 누르지 않음 |

## 89일 비용 모델 (예비 시나리오, 실제 청구값 아님)

- 공식 AWS 문서는 신규 6개월 Free Plan에서 `t3.micro`, `t3.small` 등을 적격 후보로 명시한다. `t3.micro` 서울 Linux 단가 **$0.013/h**는 실제 생성 화면에서 확인. `t3.small` 서울 Linux **약 $0.026/h**는 시세 교차자료 기준이며 **계정 생성 화면의 직접 견적은 미확인**.
- 공개 IPv4 1개를 쓰면 별도 **$0.005/h** 표준 요금이 있다. EBS gp3 서울 스토리지는 임시로 **8GiB × 약 $0.09~$0.10/GB-월**을 가정하며 AMI 기본 볼륨/실제 요금 확인 전이다. 추가 스냅샷·데이터 전송·CloudWatch·세금·T3 Unlimited 초과 CPU 크레딧은 **미포함**.

| 한 달을 730시간 실행한 가정 | `t3.micro` | `t3.small` |
|---|---:|---:|
| EC2 Linux 컴퓨팅 | 약 $9.49 | 약 $18.98 |
| 퍼블릭 IPv4 1개 | 약 $3.65 | 약 $3.65 |
| EBS gp3 8GiB 가정 | 약 $0.72~0.80 | 약 $0.72~0.80 |
| **월 기초 합계** | **약 $13.86~13.94** | **약 $23.35~23.43** |

- 비교 시나리오: 3개월 730시간/월 연속 실행이면 각각 약 $41.6 / $70.3에 추가 사용량·세금 별도. 이는 크레딧 소모 모델로 월 청구액/무료 보장을 의미하지 않는다. Free Plan은 기간 또는 크레딧 소진 중 먼저 발생하는 시점에 종료된다.
- CPU 크레딧 과금 위험을 줄이기 위해 T3는 **Standard 모드 우선 후보**이고, 최대 CPU 이용과 응답 지연은 실측해야 한다. 성능 때문에 Unlimited가 필요한 경우 먼저 비용 범위를 검토한다.

공개 근거:
- https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html
- https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html
- https://aws.amazon.com/vpc/pricing/
- https://aws.amazon.com/ec2/pricing/on-demand/
- https://www.doit.com/compute/compute/aws/ap-northeast-2/t3.small
- https://aws-pricing.com/ap-northeast-2.html

## 기존 합성 Django 앱 로컬 배포 적격성

| 테스트 | 실제 실행 결과 |
|---|---|
| 전용 `venvs/codygallery-sp01`의 pytest | **6/6 PASS**, 약 0.56초 |
| Docker build (고정 베이스 이미지, `--pull=false`) | **PASS**; `linux/amd64`, 사용자 `appuser`, 이미지 ID `sha256:9cd96d34506d45e48d07818743a6f09973f966f04689c8a4c54133c4fa14a778` |
| 루프백 임시 컨테이너의 `/healthz/`, `/probe/`, `/readyz/` | 각 **HTTP 200**, `X-Spike: codygallery-sp01` 확인 |
| 임시 컨테이너 제거 | **PASS**, 이름 충돌 없이 제거 확인 |

이 smoke는 로컬 SQLite `readyz`로 실제 Neon 연결/보안/EC2 성능/공개 배포를 입증하지 않는다.

## 다음 실행 게이트 / BLOCKED

- 다음 후보: 서울 `t3.micro`(합성 앱 비용 최소화) 또는 `t3.small`(2GiB 메모리). 적격 인스턴스·EBS·퍼블릭 IPv4·예산 경보가 Free Plan 크레딧을 실제로 얼마나 소모하는지 확인하고 최종 결정.
- **외부 자원 생성 경계:** EC2/EBS/IPv4를 새로 만들면 크레딧 소모가 발생한다. 현재는 해당 신규 자원 생성의 별도 승인 및 최소 권한 운영 경로 확인 전이므로 AWS 인스턴스 생성 **BLOCKED**, API 01-F 실측 **NOT_RUN**. 유료 전환/결제 수단 변경/타 AWS 리소스 삭제 금지.
- 생성 전 보안 기준: 불필요한 인바운드 개방 금지, 제한된 SSH 원본 또는 SSM 최소 IAM, IMDSv2 필수, 자동 비밀 저장 금지, T3 Standard 및 disk/로그/전송 비용 계측, 외부에 합성 서비스 공개 시 HTTPS/인가 경계 확인.
- 기존 Neon `codygallery`를 실험 중 강제 중단/변경 금지. DB 장애 01-D는 별도 격리 자원 확보 전 BLOCKED 후보.
- 작업 재개 시 AWS Free Plan 기간/크레딧·예산 실수신·계정 자원 상태를 재조회하고, EC2가 만들어졌는지 먼저 확인한 뒤 재중복 생성하지 않는다.
