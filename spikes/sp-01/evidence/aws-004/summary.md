# aws-004 — 격리 Neon 세션 장애·복구와 AWS 비용 재조회

- 관찰일: 2026-11-30. 표본 수집은 `2026-11-30 05:16:19 UTC` 이후. 선행 검증: [aws-003](../aws-003/summary.md).
- 실험 대상은 기존 제품 DB가 **아닌** `codygallery-sp01-aws-tls-isolated` 프로젝트의 Singapore PostgreSQL 17 `sp01_tls_probe`이다. EC2 합성 Docker 이미지 `codygallery-sp01:aws-001`에서 수행했다. 기존 Neon `codygallery` 프로젝트·실제 서비스·기존 DB 데이터는 변경하지 않았다.

## 01-D — Neon 자연 정지 복귀 및 세션 실패 복구

1. Neon 콘솔 **Computes**에서 실험 프로젝트 `production` Primary 컴퓨트가 `SUSPENDED`이고 마지막 종료가 약 10분 전임을 **DB 요청 전** 확인했다. 이후 컴퓨트 `Edit` 화면은 Free 플랜에서 **5분 유휴 시 Scale to zero**로 안내했다. 컴퓨트 설정은 변경하지 않고 취소했다.
2. 연결 문자열을 계정 UI 클립보드에서 받아 허용된 EC2로 **SSH 표준 입력**만 사용하여 전달하고 즉시 클립보드를 덮어썼다. 접속 대상의 호스트 접미사(`.neon.tech`)·DB 경로(`/sp01_tls_probe`)·자격 유무를 확인한 후, `psycopg 3.3.9`에서 `sslmode=verify-full` 및 시스템 CA 번들로 TLS 검증했다.
3. **실제 절전 후 최초 연결 + `SELECT 1` / DB 이름 검사**: **1,087.146ms**, PASS. Neon 콘솔의 사전 `SUSPENDED`와 사후 `ACTIVE`를 확인했으나, 공급자 내부 개별 시작 연산 시계열과 정밀 상관은 추가로 확보하지 않았다.
4. 새로운 PostgreSQL 연결 안에서 `pg_terminate_backend(pg_backend_pid())`를 호출해 **바로 그 연결 자신의 backend만 종료**했다. `psycopg.OperationalError`와 연결 종료를 **559.451ms** 내 관찰해 `EXPECTED_DISCONNECT` PASS. 다른 백엔드 PID를 지정하지 않았고, DB 객체 쓰기·스키마 작업·컴퓨트 강제 종료가 없다.
5. **새로운 연결**에서 TLS·`SELECT 1`·DB 이름을 다시 검증하고 종료된 backend와 PID가 달라졌음을 확인했다. 재연결은 첫 시도 **489.931ms**, PASS. 이후 신규 연결 10/10 PASS, 연결+조회 중앙값 **487.279ms**, 최대 **497.925ms**.
6. [원시 CSV](neon-resilience.csv)에 최초 연결 1, 자기 세션 종료 1, 재연결 1, 안정 연결 10 = **13개 관찰값**과 UTC, 결과 및 소요 시간을 보존했다. 연결 URI/계정/비밀번호/공인 IP는 Git에 남기지 않았다. 실패 원문에는 비밀 URI가 포함될 수 있으므로 도구는 실패 유형만 출력한다.

**판정:** `01-D`의 **실제 클라이언트 세션 장애·재연결 및 Neon 자연 유휴 복귀 부분 PASS**. 네트워크 전역 단절, Neon 서비스 자체 장애, DB 인스턴스 강제 종료·재기동, 로컬·AWS 간 데이터 복구, 사용자 트랜잭션 롤백 및 지연 재시도는 **NOT_RUN**. 기존 프로젝트 장애 조작 금지 유지.

## AWS 비용/활성 상태 재확인 (T-004 01-A/01-E)

- Edge AWS EC2 콘솔 목록은 잠시 `인스턴스 없음`으로 표시됐으나, **동일 서울 리전의 AWS CLI `describe-instances`** 결과에서는 `t3.micro` **1대 running**, `ap-northeast-2a`를 확인했다. 인스턴스 생성/추가 없음. ECS, 다른 리전 전체 자산 인벤토리 검증은 하지 않았다.
- Free Tier `get-account-plan-state`: **FREE / ACTIVE**, 예상 잔여 **USD 121.15**, Free Plan 만료 **2027-02-25 10:22:09 UTC = 19:22:09 KST**. aws-002 때와 동일하다. 이 동일 값은 차감이 없다는 증거가 아니라 반영 지연 가능성이 있다.
- AWS Budgets 기존 `My Zero-Spend Budget`는 `IncludeCredit=False`, 월 예산 USD 1, **ActualSpend USD 0.017** (`LastUpdatedTime=2026-11-30T04:42:44.936Z`). 예산 발송 실수신은 [aws-002](../aws-002/summary.md)의 근거를 이어 적용하며 새 메일 수신 여부는 이번 실행에서 재검증하지 않았다.
- Cost Explorer 2026-11 월 서비스별 조회 `Estimated=true`: EC2 Compute **USD 0**, EC2 - Other **USD 0.0000006341**, VPC **USD 0**, S3 **USD 0.0000000032**. EC2 인스턴스가 실제 실행 중임에도 비용 API의 신규 컴퓨트/EBS/공인 IPv4 실사용 금액이 구분되어 반영되지 않았다. **최종 월 비용·잔여 크레딧 감소는 IN_PROGRESS**. 예산의 USD 0.017을 이 인스턴스 사용료로 단정하지 않는다.
- 측정 직후 EC2 Docker `codygallery-sp01` 한 개 실행, SSH 루프백 `/healthz/` HTTP **200** 재확인. 공개 웹/API 포트를 추가하거나 보안 그룹을 변경하지 않았다.

## 검증 및 다음 순서

- 실행: `scripts/measure_aws_neon_recovery.py`; Python 컴파일, 스크립트 원격 구문, URI 허용/거부 경계, CSV **13개 모두 의도한 결과**, EC2 API 재접속 확인. 원본은 `neon-resilience.csv`.
- 다음: (1) AWS Cost Explorer/AWS Budgets/Free Plan 잔액 **공급자 집계 후** 재조회, (2) DB 전체 장애 복구와 데이터 내구성 시험은 전용 안전 환경·측정/롤백 게이트가 마련될 때, (3) 정식 고정 HTTPS/Discord origin 및 SP-04·SP-07 보안 검증. AWS→로컬 이전 목표 **2027-02-11** 유지.
- Render 자연 cold 01-C p95 **12.704초 FAIL**은 이번 AWS/Neon PASS와 별개로 그대로 유지. T-004 및 SP-01 전체는 **IN_PROGRESS**.
