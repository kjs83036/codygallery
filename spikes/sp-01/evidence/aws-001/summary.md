# aws-001 — 서울 EC2 합성 Django 배포 및 응답 검증

- 기준일: 2026-11-30 KST. 관련 목표: T-004 / 01-F. 사용자 승인: 서울 `t3.micro` 1대, gp3 약 8GiB, 필요 시 퍼블릭 IPv4, **합성 앱 검증 목적**.
- 소스 고정: Django fixture `63654cf114fa9a82f633243955761936941fd6d4`; 최초 부트스트랩 `5c8e740`, 수정판 `97dd00f7489afe4c6c18d6c0afaa22a14b624b76`. 운영 계정·학생·Discord 데이터/Neon DB URL을 사용하지 않음.
- **실제 AWS 생성 및 합성 배포 PASS**. 공식 제품 배포/P0 종료/장기 무료 보장은 아님.

## 배포 자원과 접근 경계

| 항목 | AWS 실제 조회 또는 SSH 확인 |
|---|---|
| 리전/용도 | 서울 `ap-northeast-2`, `codygallery-sp01-aws-001` |
| EC2 | `t3.micro`, Amazon Linux 2023 x86_64, `running` |
| EBS | 루트 **gp3 8GiB / Encrypted=True**, 인스턴스 종료 시 삭제 옵션 |
| CPU 크레딧 | **standard** (Unlimited 아님) |
| 메타데이터 | **IMDSv2 required** |
| SSH | 프로젝트 전용 로컬 개인키 및 AWS 등록 공개키; 보안 그룹 인바운드는 현재 운영 PC의 **/32 한 IP에서 22/tcp만**. 원본 IP/계정 식별값/개인키/퍼블릭 인스턴스 주소는 공개 저장소에 기록하지 않음 |
| API 제공 | `127.0.0.1:8000`에만 Docker 바인딩, SSH 포트 전달로 검증. 공개 HTTP/HTTPS 서비스가 아님 |
| 컨테이너 | `codygallery-sp01:aws-001`, 비관리자 `appuser`, `read-only=true`, `restart=unless-stopped`, Docker systemd `enabled/active` |
| 부팅 후 자원 참고값 | 루트 디스크 8.0GiB 중 약 2.7GiB 사용/5.3GiB 여유; 메모리 913MiB 중 사용 320MiB(페이지 캐시 포함), 스왑 511MiB/사용 0. 테스트 중 컨테이너 메모리 약 45.22MiB |

## 최초 실패와 수정/재시도

1. 첫 EC2 user-data는 `dnf install -y docker curl tar`에서 **AL2023 기존 `curl-minimal`과 `curl` 패키지 충돌**로 실패했다. `cloud-init status --long`은 해당 1차 실행에 대해 `status: error`를 기록했고, 이 사실을 덮지 않는다.
2. 실제 인스턴스에서 `curl` 및 `tar`가 이미 설치됨을 확인하고 부트스트랩을 `dnf install -y docker`로 최소 수정했다(커밋 `97dd00f`). 로컬 Bash 구문 검사 PASS.
3. 수정 파일을 **사용자 PC에서 SSH/SCP로 직접 전송**, 서버에서 SHA-256 `325bd0f903666a5ee14df9162684f4c4a14944407e053c2efe71deaa24ac2cad`가 로컬 Git 내용과 일치함을 확인한 뒤 한 번 재실행했다.
4. Docker 설치, 512MiB 임시 스왑 구성, GitHub 고정 SHA 소스 내려받기, 이미지 빌드 및 컨테이너 시작 성공. 서버 로그 `AWS_SP01_BOOTSTRAP_PASS` 확인. 최초 실패 user-data 원본은 EC2 인스턴스에 남아 있으므로 **추후 신규 서버 생성 시 저장소의 수정판**을 사용해야 한다.

## 실제 API 원시 계측

동일 사용자의 Windows PC → SSH 터널 → EC2 루프백 Docker API. `scripts/measure_http.py`의 `httpx.Client` 재사용, `--count 30`, `--interval 0`, HTTP 200·응답 마커·`X-Spike` 동시 확인. p95는 nearest-rank `ceil(0.95×n)`. **HTTPS/직접 공개망 조건이 아니므로 Render 공개 API 절대 성능과 동일 조건의 비교가 아니다.**

| 케이스 | 성공/전체 | p50 총 응답 | p95 총 응답 | 최대 |
|---|---|---:|---:|---:|
| [health](health-tunnel-30.csv) | **30/30** | 125.51ms | 128.04ms | 128.38ms |
| [probe](probe-tunnel-30.csv) | **30/30** | 125.64ms | 152.71ms | 159.30ms |
| [ready](ready-tunnel-30.csv) | **30/30** | 125.83ms | 157.66ms | 186.81ms |

- API 총 **90/90 PASS**; 종료 후 로컬 SSH 터널 프로세스 정리 확인.
- `/readyz/`는 서버의 **합성 로컬 SQLite** 준비 조회이며 기존 Neon Free를 호출하지 않는다. 따라서 AWS↔Neon RTT 및 실제 PostgreSQL 장애 성능으로 해석 금지.
- 사용자가 승인한 **합성 인스턴스 한 대만** 생성했다. 기존 Cloudflare Pages·Render·Neon 서비스와 데이터는 변경하지 않았다.

## 실제 재부팅/복귀 검증

- EC2 OS에 대해 1회 정상 재부팅 요청. 재부팅 도중 첫 SSH 재접속 시도는 타임아웃됐으며, 검증 PowerShell이 해당 정상 구간을 예외 처리해 일찍 종료되는 **검증기 오류**가 있었다.
- 재부팅을 **재요청하지 않고**, SSH 읽기 전용 재조회로 재부팅 후 OS 시작 시각 `2026-11-30 04:23:34 UTC`, Docker `active`, 동일 기존 컨테이너 ID의 `Up` 상태 및 `/healthz/` HTTP 200을 확인. **자동 복귀 PASS**.
- 이번 측정은 제어된 재부팅/재가동 후 정상화 확인이지 **장시간 실제 유휴 요청 지연 측정이 아니다**.

## 비용·운영·잔여 게이트

- AWS EC2 실제 생성으로 **Free Plan 크레딧에서 차감될 수 있는 사용량 발생이 시작됨**. 사전 콘솔에서 Free Plan 89일 잔여·크레딧 사용 가능·월 $1 예산과 실제 비용 >$0.01 알림을 확인했지만, 신규 인스턴스의 **최종 청구 데이터·크레딧 실시간 차감·알림 수신은 NOT_RUN**(Billing 반영 지연 가능).
- `t3.micro` 서울 Linux 온디맨드 단가는 생성 화면에서 **$0.013/h**, 공개 IPv4 1개 표준 단가는 **$0.005/h**. EBS·전송량·세금 등 포함한 실제 비용은 계정 Cost Explorer/Billing에 반영된 뒤 재검증한다.
- **01-F IN_PROGRESS:** 장시간 유휴 후 첫 요청, 외부 HTTPS 동일조건 30회, 실제 AWS↔Neon TLS 조회, EBS/네트워크/CPU·크레딧 비용 관찰, 장애 상황, 로컬 서버 이전 리허설은 미실행.
- Render 01-C **FAIL (p95 12,703.63ms)**, 실제 Neon DB 장애 01-D, 이전 Pages URL 긴급 제거 SP-04, URL 검증 격리 SP-07 등은 별도 검증 상태를 유지한다.
