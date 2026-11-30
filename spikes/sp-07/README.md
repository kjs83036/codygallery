# SP-07 — 외부 URL 검사 네트워크 격리

- 기준: [`TECHNICAL_VALIDATION.md` 07-A~F](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `local-canary-001~004`는 개발 PC의 자체 Docker internal 네트워크 canary를 검증했다. [owned-egress-003](evidence/owned-egress-003/summary.md)에서 **소유한 Cloudflare Pages HTTPS와 별도 자체 internal canary를 로컬 Docker bridge에서 9/9 검증**했다. 일반 사설망/metadata 격리·DNS 재바인딩·redirect·앱 연동·AWS/로컬 후보의 완전한 egress 정책은 **NOT_RUN**.
- `run_local_canary.py`는 고정된 이름이 이미 존재하면 시작을 거부하고, 생성한 Docker 리소스만 종료·삭제한다. 호스트에 포트를 공개하거나 기존 네트워크/서비스를 변경하지 않는다.
- 테스트 이미지는 이미 로컬에 설치된 `python:3.12-alpine`; 두 HTTP fixture와 검사 컨테이너에 읽기 전용 파일시스템, 모든 capability 제거, `no-new-privileges`, 메모리 128MiB·프로세스 64개 상한을 적용했다.

## 실행 및 안전 범위

AWS 후속 [aws-07f-008](evidence/aws-07f-008/summary.md): 새 인스턴스 없이 기존 서울 EC2의 별도 Docker netns에만 출력 방화벽을 적용하고, 소유 HTTPS와 사설 canary·최소권한을 **23/23 부분 PASS**로 확인했다. [호스트 실험기](aws_07f_host.py)와 [별도 검사기](aws_07f_check.py)를 격리 합성 fixture와 함께 사용했다. 실패·성공 모두 생성 리소스만 정리하며 서버 임시 코드는 별도로 제거한다. 컨테이너 자체 DNS가 실패해 호스트 사전 고정 IP를 사용하므로 **운영 보안 격리·07-F 최종 검증은 미완료**다.

후속 [guarded-canary-001](evidence/guarded-canary-001/summary.md)은 [실험용 IP 고정 HTTP 요청기](guarded_http.py)에 대한 pytest 44개, 동일 Docker bridge에서 도달 가능한 자체 canary 7/7, 소유 Cloudflare V2 실제 HTTPS **Windows 3/3 + 최소권한 Docker 3/3 PASS**를 기록했다. 로컬 회귀는 기존 개발 가상환경에서 Python pytest의 spikes/sp-07/tests를 실행한다. [자체 canary 실행기](run_guarded_canary.py)와 [소유 V2 통신 실행기](run_guarded_live.py)는 각각 미존재 evidence 폴더의 result.json을 출력으로 지정하며 기존 결과를 덮어쓰지 않는다. 운영 네트워크 전체 차단은 NOT_RUN이고 AWS 07-F는 고정-IP/사설 canary 부분 23/23 PASS, 전체 미완료이다.

프로젝트 루트에서 설치된 Python 3.12 및 Docker Desktop으로 `python spikes/sp-07/run_local_canary.py --output spikes/sp-07/evidence/<new-run>/result.json`을 실행한다. 결과 경로가 이미 있으면 중단하며 현재 증거를 덮어쓰지 않는다.

canary는 다른 내부 네트워크에서만 접근 가능하고, HEAD로 양쪽 서버 준비를 확인한 뒤 GET 양성 대조 1회로 서버 작동을 확인한다. 시스템 프록시는 사용하지 않으며, 허용망 fixture 5회 성공·다른 네트워크 canary 5회 거부·각 시도 시 원래 네트워크 canary 생존 5회·수신 로그의 GET 1건을 확인한다. 종료 후 모든 자체 생성 컨테이너/네트워크 제거를 확인한다. [실행 결과](RESULT.md)를 참조한다.

[`run_owned_egress.py`](run_owned_egress.py)는 기존 SP-04 테스트 프로젝트가 유지될 때만 실행할 수 있다. `--internal` 사설 canary와 외부로 나갈 수 있는 일회용 bridge를 별도로 생성하고 자체 Cloudflare V2 본문/해시와 canary 수신 로그를 검증한다. 출력은 새로운 `evidence/<run-id>/result.json`로 지정한다. Docker bridge의 전체 사설망 차단 효과는 입증되지 않았으므로 이 코드를 운영 URL 검사기로 재사용하면 안 된다.

**운영 사용 금지:** Docker `--internal`은 외부 인터넷까지 막으므로 실제 URL 접속 검사의 적합성을 의미하지 않는다. 공인 egress 허용과 private/metadata 경로 거부를 동시에 증명할 격리 네트워크, DNS/redirect 재검증, 서비스 계정·비밀·파일 접근 부재, 실제 AWS/로컬 운영 경계 실증이 필요하다.
