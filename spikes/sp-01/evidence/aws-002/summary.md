# aws-002 — Free Plan 잔액, 실제 비용 경보 및 EC2 상태 재검증

- 관찰일: 2026-11-30 KST. 목표: `T-004` / SP-01 `01-A`·`01-E`·`01-F`.
- 방법: 기존 로그인 AWS CloudShell의 **읽기 전용 조회**, 기존 월 비용 예산의 단일 옵션 수정 후 재조회, 연결된 Gmail 수신 확인, 기존 승인 EC2에 SSH로 읽기 전용 점검. 새 인스턴스·DB·유료 자원 생성 없음.
- 공개 저장소에 계정 번호, 크레딧 ID, 퍼블릭 IP, 이메일 주소, SSH 키, 관리 링크의 개인 식별자를 보관하지 않는다.

## 1. 무료 플랜과 크레딧

`aws freetier get-account-plan-state --region us-east-1`의 계정 식별값을 제외한 필드를 실측했다.

| 항목 | 관찰 결과 |
|---|---|
| 플랜 / 상태 | `FREE` / `ACTIVE` |
| 예상 잔여 크레딧 | **USD 121.15** |
| Free Plan 만료 | **2027-02-25 10:22:09 UTC** = **2027-02-25 19:22:09 KST** |
| Billing Credits 화면의 가용 / 예상 잔여 | **USD 121.17 / USD 121.15** |
| Credits 화면의 확정 사용 / 예상 사용 | **USD 18.83 / USD 18.85** |
| 활성 크레딧 | 3개, 합계 발행 USD 140.00, 각 크레딧 화면의 만료일 **2027-08-25** |

크레딧별 만료일은 **Free Plan 종료 시각과 다르다**. 계획대로 **2027-02-11까지** 로컬 이전을 마치는 것을 최소 14일 여유 목표로 사용한다. 이 목표일은 요금 보장이 아니며 잔액 소진·무료 정책 변경 시 앞당겨야 한다. Credits 화면은 월말/월초 정보 지연과 예상 금액의 약 24시간 갱신 가능성을 안내한다. 본 관찰만으로 EC2 시작 직후의 특정 크레딧 차감액을 분리 산정할 수 없다.

## 2. 청구·예산·경보 실측

- Cost Explorer `get-cost-and-usage`에서 `2026-11-29`와 `2026-11-30` 일별 `UnblendedCost`는 각 **USD 0.00**이며 두 구간 모두 `Estimated=True`. 신규 인스턴스의 최종 청구액 증거로 사용하지 않는다.
- 기존 **`My Zero-Spend Budget`**: 월 `COST` 한도 USD 1.00, `ACTUAL > USD 0.01` 통지 1개, `EMAIL` 구독자 존재. 최초 `CostTypes.IncludeCredit=True`, 예산 조회 실제 비용 0.00, 통지 상태 `OK` 확인.
- 기존 예산의 **`CostTypes.IncludeCredit`만 `False`로 수정**했다. 기존 예산 금액·월 주기·통지 조건·수신 방식은 유지. AWS CLI `update-budget` 직후 재조회에서 `IncludeCredit=False`, 월 실제 비용 **USD 0.017**, 통지 상태 **`ALARM`** 확인.
- 연결된 Gmail에서 AWS Budgets 경보 메일 **실수신** 확인: `2026-11-30 04:33:59 UTC` = `13:33:59 KST`; 메일 본문에 `ACTUAL > USD 0.01`, 실제 월 금액 **USD 0.02**(표시 반올림) 명시. **비용 발생→경보 상태 변경→이메일 수신 PASS**.
- AWS 예산에 크레딧을 포함할 경우 사용료가 크레딧으로 상쇄되어 실제 사용을 감지하기 어렵다. 변경 후 현 월의 크레딧 적용 전 비용을 감시한다. AWS Budgets의 공급자 처리 지연은 존재하며 **예산 경보는 사용량 자동 중단이나 잔액 부족 경보를 보장하지 않는다**.

## 3. 서버 상태 재검증

- 기존 SSH 개인키로 기존 EC2에 재접속해 `systemctl is-active docker`=`active`, 로컬 `GET /healthz/`=**HTTP 200**을 확인했다.
- `sudo -n docker ps`에서 합성 컨테이너 `running`, `docker inspect`에서 `restart=unless-stopped`, `read-only=true` 확인. 일반 `ec2-user`가 Docker 소켓을 직접 조회하면 permission denied였으며, 읽기 전용 `sudo -n` 조회로 정상 검증했다. Docker 서비스/컨테이너 장애로 해석하지 않는다.
- 루트 디스크 8.0GiB 중 여유 약 **5.3GiB**, 컨테이너 재부팅 후 11분 이상 가동. `free -m`에서 메모리 `available` **533MiB**, Swap **0MiB**를 확인. `aws-bootstrap.sh`의 512MiB 스왑은 이미지 빌드 시 한 번 활성화하는 **임시 스왑**으로, 재부팅 영속화는 구현되어 있지 않다. 실제 제품의 장기 메모리 한계는 아직 검증되지 않았다.

## 4. 판정과 다음 항목

| 케이스 | 판정 | 남은 조건 |
|---|---|---|
| AWS Free Plan 잔액·정확한 기간 확인 | **PASS (관찰 시점)** | 이후 사용량/만료일 재조회 |
| 월 실제 비용 경보 및 Gmail 수신 | **PASS** | 지속적 수신·사용량 증가에 따른 반영 지연 추적 |
| 개별 EC2/EBS/IPv4 세부 청구액과 크레딧 차감 전후 변화 | **IN_PROGRESS** | 반영 후 서비스·일자별 세부 사용량과 잔액 재조회 |
| EC2 실행·부팅 후 Docker 기본 접근성 | **PASS (추가 스모크)** | 실제 제품 자원 소비·장기 가용성은 별도 |
| 장시간 유휴 후 첫 요청, AWS↔Neon 실제 TLS, 공개 HTTPS 30회 | **NOT_RUN** | 장시간 유휴 관찰 조건/분리 DB 소유권/외부 HTTPS 안전 게이트 |
| Neon 강제 장애, 긴급 제거/이전 Pages URL 차단, 외부 URL 요청 격리 | **BLOCKED/NOT_RUN** | 기존 DB 변경 금지; SP-04·07 전용 격리·검증 게이트 |

이번 결과로 `T-004` 또는 SP-01 전체를 `DONE` 처리하지 않는다. 이전 Render 자연 cold 10회 p95 12.704초 `FAIL`도 유지한다.

참고: https://docs.aws.amazon.com/cli/latest/reference/freetier/get-account-plan-state.html · https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_budgets_CostTypes.html · https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html
