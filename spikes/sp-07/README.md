# SP-07 — 외부 URL 검사 네트워크 격리

- 기준: [`TECHNICAL_VALIDATION.md` 07-A~F](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `local-canary-001`은 현 Windows 개발 PC의 Docker Desktop에서 **서로 다른 두 `--internal` 네트워크**에 있는 자가 소유 fixture/canary만 사용했다. 실제 공개 인터넷 접근·DNS 재바인딩·redirect·앱 서비스와 통합·AWS/로컬 후보의 egress 정책은 **NOT_RUN**.
- `run_local_canary.py`는 고정된 이름이 이미 존재하면 시작을 거부하고, 생성한 Docker 리소스만 종료·삭제한다. 호스트에 포트를 공개하거나 기존 네트워크/서비스를 변경하지 않는다.
- 테스트 이미지는 이미 로컬에 설치된 `python:3.12-alpine`; 두 HTTP fixture와 검사 컨테이너에 읽기 전용 파일시스템, 모든 capability 제거, `no-new-privileges`, 메모리 128MiB·프로세스 64개 상한을 적용했다.

## 실행 및 안전 범위

프로젝트 루트에서 설치된 Python 3.12 및 Docker Desktop으로 `python spikes/sp-07/run_local_canary.py --output spikes/sp-07/evidence/<new-run>/result.json`을 실행한다. 결과 경로가 이미 있으면 중단하며 현재 증거를 덮어쓰지 않는다.

canary는 다른 내부 네트워크에서만 접근 가능하고, HEAD로 양쪽 서버 준비를 확인한 뒤 GET 양성 대조 1회로 서버 작동을 확인한다. 시스템 프록시는 사용하지 않으며, 허용망 fixture 5회 성공·다른 네트워크 canary 5회 거부·각 시도 시 원래 네트워크 canary 생존 5회·수신 로그의 GET 1건을 확인한다. 종료 후 모든 자체 생성 컨테이너/네트워크 제거를 확인한다. [실행 결과](RESULT.md)를 참조한다.

**운영 사용 금지:** Docker `--internal`은 외부 인터넷까지 막으므로 실제 URL 접속 검사의 적합성을 의미하지 않는다. 공인 egress 허용과 private/metadata 경로 거부를 동시에 증명할 격리 네트워크, DNS/redirect 재검증, 서비스 계정·비밀·파일 접근 부재, 실제 AWS/로컬 운영 경계 실증이 필요하다.
