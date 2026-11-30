# SP-07 결과 — 진행 중

## owned-egress-001~003 — 실제 소유 HTTPS·자체 canary (2026-11-30 KST)

- [003 결과](evidence/owned-egress-003/result.json) · [상세 한계](evidence/owned-egress-003/summary.md): 로컬 Docker 비-internal bridge에서 소유 Cloudflare Pages 합성 V2 실제 HTTPS **3/3 본문 SHA 일치**, 별도 internal 네트워크 canary 접근 **3/3 차단**, canary 수신 로그 양성 대조 1건·비허용 GET 0건, 최소권한/네트워크 설정 2건을 합쳐 **9/9 PASS**. 자원 잔존 0.
- 첫 실행 [001](evidence/owned-egress-001/result.json)은 **5/9 FAIL**(공인 fixture HTTP 오류와 로그 수집 실패), [002](evidence/owned-egress-002/result.json)은 **8/9 FAIL**(로그 stderr 누락). 수집기 수정 후 003 PASS. 최초 HTTP 오류의 상세 상태 코드가 없어 정확한 원인은 미확정이며 최초 실패 표본은 보존했다.
- **로컬 Docker bridge에서 특정 자체 canary의 경로만 차단**한 결과로, 모든 사설망/metadata egress 격리 또는 AWS·향후 로컬 운영 후보의 07-F 합격을 주장하지 않는다. DNS rebinding/redirect, IP/IPv6 전범위, 시간·메모리·동시 상한, 비밀/파일/DB 격리 **NOT_RUN**. SP-07 전체 **IN_PROGRESS**, 실제 URL 검사 공개 **BLOCKED**.

## local-canary-001 (2026-11-30 KST)

- 현 개발 PC Docker Desktop, 로컬 `python:3.12-alpine`, 자가 소유 fixture·canary에만 HTTP 요청.
- [`result.json`](evidence/local-canary-001/result.json): **14/14 PASS**. 각 컨테이너 보안 옵션 2건, canary 양성 대조 1건, 공개 fixture 5/5, 다른 내부 네트워크의 canary 차단 5/5, canary 로그 불필요 수신 0건.
- canary 실제 HTTP GET은 **정상 양성 대조 1건만** 기록. Docker `--internal`, `--read-only`, `--cap-drop ALL`, `no-new-privileges` 적용 확인.
- `cleanup_confirmed=true`; 종료 후 별도 `docker ps -a` 및 `docker network ls`에서 생성한 리소스 잔존 **0건** 확인.
- **SP-07 전체 IN_PROGRESS:** 07-A~E 로컬 자체 canary의 일부 네트워크/최소권한 검사만 PASS. 일반 공인 HTTP(S) 연결, DNS rebinding·redirect·시간/과대 응답·동시성 및 실제 후보 환경 07-F는 **NOT_RUN**. SP-06 URL 문자열 검증으로 실제 egress 안전을 대체하지 않는다.

## 로컬 격리 회귀 (2026-11-30 KST)

- [`local-canary-002`](evidence/local-canary-002/result.json)와 [`local-canary-003`](evidence/local-canary-003/result.json) **14/14 PASS**: 시작 준비 시 GET 중복 집계를 막기 위해 HEAD readiness 확인 뒤 canary GET을 정확히 한 번만 수행.
- Docker 부재 응답의 `network ... not found` 형식 확인·오류 구분을 보완하고 **시스템 HTTP 프록시를 사용하지 않도록 설정**. [`local-canary-004`](evidence/local-canary-004/result.json) **19/19 PASS**: 실제 격리 canary 차단 5/5 동안 원래 자체 네트워크의 canary 생존 HEAD **5/5** 확인, canary 자체 수신 GET 1건(양성 대조), 예상 밖 GET 0건. `cleanup_confirmed=true` 및 외부 Docker 목록 잔존 0 확인.
- 이 19건은 내부망 **단일 개발 PC** 증거이며 실제 공인 인터넷 egress, 프록시/라우팅 우회 통제·DNS/redirect 및 운영 후보 07-F의 대체 근거가 아니다.

## 다음 게이트

1. 소유한 public endpoint와 private canary를 함께 사용해 공인 인터넷 egress 가능 환경에서 사설/링크로컬/IPv6·실제 연결 대상 제어와 DNS·redirect 경계를 검증한다.
2. DB 비밀·호스트 파일/소켓 미접근, 응답 최대 1MiB·총 10초·동시 2개 후보 상한을 검증한다.
3. AWS 후보 및 향후 실제 이전 PC에서 동일 시나리오를 재시험한다. 운영 데이터·제3자 URL·실제 metadata endpoint는 시험 대상에서 제외한다.
