# SP-07 — 외부 URL 검사 네트워크 격리

- 기준: [`TECHNICAL_VALIDATION.md` 07-A~F](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** [AWS 07-F 직접 DNS·안전 redirect 28/28](evidence/aws-07f-010/summary.md), [제어 DNS 기반 실제 HTTPS 302→사설 IP 재바인딩 26/26](evidence/aws-rebind-001/summary.md), [로컬 Linux 자원 제한 10/10](evidence/limits-local-002/summary.md), [개발 PC IPv4·IPv6·합성 DB 내부망 26/26](evidence/ipv6-internal-003/summary.md), [실제 HTTPS 절대 302·통제된 사설 DNS 목적지 12/12](evidence/absolute-local-001/summary.md) 부분 PASS. 실제 공인 권한 DNS·다른 AWS VPC/LAN/metadata/IPv6 공격·운영 DB/앱 연동·AWS 동일 자원 제한은 NOT_RUN/BLOCKED.
- 2026-12-02 [동일 로컬 Docker 자원 제한 재현](evidence/limits-local-003/summary.md) **10/10 PASS**. AWS 재실행 보안 도구 차단은 해제되지 않았으며 로컬 재현을 AWS 합격으로 표시하지 않는다.
- `run_local_canary.py`는 고정된 이름이 이미 존재하면 시작을 거부하고, 생성한 Docker 리소스만 종료·삭제한다. 호스트에 포트를 공개하거나 기존 네트워크/서비스를 변경하지 않는다.
- 테스트 이미지는 이미 로컬에 설치된 `python:3.12-alpine`; 두 HTTP fixture와 검사 컨테이너에 읽기 전용 파일시스템, 모든 capability 제거, `no-new-privileges`, 메모리 128MiB·프로세스 64개 상한을 적용했다.

## 실행 및 안전 범위

[절대 URL redirect 실험](evidence/absolute-local-001/summary.md)은 소유한 별도 Cloudflare preview에서 정상적인 외부 HTTPS Location만 반환하고, Docker 검사기에서 목적지 DNS 응답을 소유 사설 canary 주소로 바꿔 연결 전 거부를 확인한다. [실행기](run_absolute_redirect.py), [검사기](check_absolute_redirect.py), [별도 Cloudflare fixture](fixtures/absolute-001/_redirects)로 재현 가능하나 preview는 이미 삭제되어 새로운 테스트 배포 없이는 바로 실행되지 않는다. 운영 URL 검사기로 사용 금지.

로컬 [IPv4/IPv6 이중 내부망 검사기](run_ipv6_canary.py)는 서로 다른 Docker 내부망의 실제 TCP를 비교하고, 합성 DB fixture 연결과 HTTP 수신 로그를 검사한다. [최종 003 증거](evidence/ipv6-internal-003/summary.md)는 26/26 PASS이지만 **Docker 내부망 분리 외의 운영 egress 격리를 증명하지 않는다**. 실험에 실제 metadata/DB 주소로 접속하거나 비밀을 사용하지 않았다.

새 [AWS 제어 DNS 재바인딩 실험](evidence/aws-rebind-001/summary.md)은 [자체 UDP DNS 서버](owned_rebind_dns.py), [검사기](aws_rebind_check.py) 및 [호스트 독립 실행기](aws_rebind_host.py)를 사용한다. 소유 Pages preview에서 실제 302를 받은 뒤 첫 공인 답변이 다음 hop에서 사설 canary로 전환되면 검사기가 차단하는지 확인했다. 실험 preview는 이미 삭제되었으며 다시 실행하려면 새로운 소유 preview의 범위·별칭을 확인해야 한다. [Linux 네트워크 없는 자원 제한 실험기](aws_limits_probe.py)는 AWS와 독립적으로 재현되며 AWS 실행 자체는 현재 BLOCKED이다. 이 코드들은 운영 URL 검사기에 연결하지 않는다.

AWS 기존 008은 DNS가 실패한 시점의 호스트 사전 IP 고정 **23/23 부분 PASS** 기록이다. [단일 VPC DNS 53 예외 진단](evidence/aws-dns-002/summary.md) 10/10 후 [AWS 009 직접 DNS 25/25, AWS 010 실제 redirect 28/28](evidence/aws-07f-010/summary.md)로 진전했다. [기존 호스트 실험기](aws_07f_host.py)·[검사기](aws_07f_check.py)와 [선택적 redirect 검사기](aws_redirect_check.py)를 격리 fixture와 함께 사용한다. preview는 이미 삭제돼 재실행하려면 새로운 소유 preview가 필요하다. 재현: [redirect 규칙](fixtures/redirect-001/_redirects), [1MiB+ fixture 생성기](prepare_redirect_fixture.py).

후속 [guarded-canary-001](evidence/guarded-canary-001/summary.md)은 [실험용 IP 고정 HTTP 요청기](guarded_http.py)에 대한 pytest 44개, 동일 Docker bridge에서 도달 가능한 자체 canary 7/7, 소유 Cloudflare V2 실제 HTTPS **Windows 3/3 + 최소권한 Docker 3/3 PASS**를 기록했다. 로컬 회귀는 기존 개발 가상환경에서 Python pytest의 spikes/sp-07/tests를 실행한다. [자체 canary 실행기](run_guarded_canary.py)와 [소유 V2 통신 실행기](run_guarded_live.py)는 각각 미존재 evidence 폴더의 result.json을 출력으로 지정하며 기존 결과를 덮어쓰지 않는다. 운영 네트워크 전체 차단은 NOT_RUN이고 AWS 07-F는 직접 DNS·안전 redirect 부분 28/28 PASS, 전체 미완료이다.

프로젝트 루트에서 설치된 Python 3.12 및 Docker Desktop으로 `python spikes/sp-07/run_local_canary.py --output spikes/sp-07/evidence/<new-run>/result.json`을 실행한다. 결과 경로가 이미 있으면 중단하며 현재 증거를 덮어쓰지 않는다.

canary는 다른 내부 네트워크에서만 접근 가능하고, HEAD로 양쪽 서버 준비를 확인한 뒤 GET 양성 대조 1회로 서버 작동을 확인한다. 시스템 프록시는 사용하지 않으며, 허용망 fixture 5회 성공·다른 네트워크 canary 5회 거부·각 시도 시 원래 네트워크 canary 생존 5회·수신 로그의 GET 1건을 확인한다. 종료 후 모든 자체 생성 컨테이너/네트워크 제거를 확인한다. [실행 결과](RESULT.md)를 참조한다.

[`run_owned_egress.py`](run_owned_egress.py)는 기존 SP-04 테스트 프로젝트가 유지될 때만 실행할 수 있다. `--internal` 사설 canary와 외부로 나갈 수 있는 일회용 bridge를 별도로 생성하고 자체 Cloudflare V2 본문/해시와 canary 수신 로그를 검증한다. 출력은 새로운 `evidence/<run-id>/result.json`로 지정한다. Docker bridge의 전체 사설망 차단 효과는 입증되지 않았으므로 이 코드를 운영 URL 검사기로 재사용하면 안 된다.

**운영 사용 금지:** Docker `--internal`은 외부 인터넷까지 막으므로 실제 URL 접속 검사의 적합성을 의미하지 않는다. 공인 egress 허용과 private/metadata 경로 거부를 동시에 증명할 격리 네트워크, DNS/redirect 재검증, 서비스 계정·비밀·파일 접근 부재, 실제 AWS/로컬 운영 경계 실증이 필요하다.
