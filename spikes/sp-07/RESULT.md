# SP-07 결과 — 진행 중

## local-canary-001 (2026-11-30 KST)

- 현 개발 PC Docker Desktop, 로컬 `python:3.12-alpine`, 자가 소유 fixture·canary에만 HTTP 요청.
- [`result.json`](evidence/local-canary-001/result.json): **14/14 PASS**. 각 컨테이너 보안 옵션 2건, canary 양성 대조 1건, 공개 fixture 5/5, 다른 내부 네트워크의 canary 차단 5/5, canary 로그 불필요 수신 0건.
- canary 실제 HTTP GET은 **정상 양성 대조 1건만** 기록. Docker `--internal`, `--read-only`, `--cap-drop ALL`, `no-new-privileges` 적용 확인.
- `cleanup_confirmed=true`; 종료 후 별도 `docker ps -a` 및 `docker network ls`에서 생성한 리소스 잔존 **0건** 확인.
- **SP-07 전체 IN_PROGRESS:** 07-A~E 로컬 자체 canary의 일부 네트워크/최소권한 검사만 PASS. 일반 공인 HTTP(S) 연결, DNS rebinding·redirect·시간/과대 응답·동시성 및 실제 후보 환경 07-F는 **NOT_RUN**. SP-06 URL 문자열 검증으로 실제 egress 안전을 대체하지 않는다.

## 다음 게이트

1. 소유한 public endpoint와 private canary를 함께 사용해 공인 인터넷 egress 가능 환경에서 사설/링크로컬/IPv6·실제 연결 대상 제어와 DNS·redirect 경계를 검증한다.
2. DB 비밀·호스트 파일/소켓 미접근, 응답 최대 1MiB·총 10초·동시 2개 후보 상한을 검증한다.
3. AWS 후보 및 향후 실제 이전 PC에서 동일 시나리오를 재시험한다. 운영 데이터·제3자 URL·실제 metadata endpoint는 시험 대상에서 제외한다.
