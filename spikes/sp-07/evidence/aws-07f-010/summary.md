# aws-07f-009/010 — AWS 직접 DNS 복구와 실제 소유 리다이렉트

- 2026-11-30 KST, 기존 승인된 서울 EC2 한 대에서 동일한 전용 Docker 네임스페이스 경계로 검증. [이전 008](../aws-07f-008/summary.md)의 호스트 사전 IP 고정 **23/23 부분 PASS**를 그대로 보존하고, [VPC DNS 경로 진단](../aws-dns-002/summary.md)의 결과를 적용했다.
- [AWS 009 원시 결과](../aws-07f-009/result.json): **25/25 PASS**, 검사 컨테이너가 자체 DNS 질의를 수행. 해당 VPC의 단일 이름 서버 TCP·UDP 53만 예외로 열고, 공인 IP 검사·IP 직접 연결·TLS SNI 및 본문 SHA 일치 **3/3**. 같은 bridge 자체 canary HTTP 접근 **3/3 차단** 및 양성 대조 GET 1건, 비허용 GET 0. IPv4 기본 DROP·사설/링크로컬/metadata REJECT와 IPv6 기본 DROP 유지. cleanup_confirmed=true.
- [AWS 010 최종 원시 결과](result.json): **28/28 PASS**. 추가 3건은 별도 소유 Cloudflare Pages 미리보기의 실제 302 한 hop 후 JSON 본문 완전 일치, 루프 리다이렉트 상한 초과 차단, 실제 **1MiB+1바이트** 응답 거부이다. 검사 컨테이너 직접 DNS·IP 고정/TLS/SNI 조건 동일, 기존 Django 정상 실행 및 생성 Docker 자원 모두 정리.
- Windows의 동일 소유 테스트 페이지 [실제 요청 3/3](../aws-redirect-local-001/result.json)도 성공.

## Cloudflare 리다이렉트 fixture의 생명주기

- 기존 무료 실험 프로젝트 **codygallery-sp04-20261130a**에서 production branch **main**을 건드리지 않고 preview branch **sp07-net-20261130**에 합성 fixture를 1회 배포했다. 미리보기 배포 ID: **0517a4b6-4e39-40b8-892c-d575b4c596fa**. 이 배포에만 synthetic redirect 302·302 반복·과대 본문을 넣었다. 정적 코드: [redirect-001 규칙](../../fixtures/redirect-001/_redirects) 및 [재현 생성기](../../prepare_redirect_fixture.py).
- 추가한 private-hop → 사설 IP 주소 규칙은 Cloudflare가 HTTP **404**로 응답해 검사기 차단 실험으로는 **NOT_RUN**. 사설 IP로 실제 연결하거나 AWS metadata 엔드포인트를 조회하지 않았다. 금지 hop의 합성/자체 canary 검사 증거는 별도이다.
- 실험 종료 후 **오직 이번 preview ID**를 Wrangler에서 강제 삭제했고 성공 메시지를 확인했다. preview 별칭과 고유 배포 주소에서 각각 **404**, 기존 production V2의 gallery 주소는 **200 및 원본 SHA256 일치**. 삭제 후 배포 목록에 기존 V2 production ID **615d9137-2ddb-4f75-9e4c-2dce587f2829**만 남았다.
- AWS 서버에 복사한 임시 코드/fixture 디렉터리도 정상 회수 후 제거했다. 최종 SSH 검증은 **기존 codygallery-sp01 컨테이너 하나만 실행, Docker 네트워크 bridge/host/none, Django healthz 200**. 신규 유료·카드/EC2/보안 그룹·학생 데이터 변경 없음.

## 판정

- **부분 PASS:** AWS 실제 DNS 서버 지정, 각 실제 HTTPS 요청의 주소 검증 및 TLS, 자체 canary의 차단, 정상 302와 안전한 리다이렉트·크기 상한; 임시 자원 제거.
- **NOT_RUN:** 실제 DNS 서버가 응답을 공인↔사설로 변경하는 상황, 실제 외부 서버의 사설 목적지 redirect (Cloudflare 해당 fixture를 404 처리), EC2 10초 timeout·동시 2개·작업 취소/실패 후 자원 격리 전범위, 다른 VPC/metadata/IPv6의 별도 공격 경로·운영 비밀 DB 감사 및 실제 이전 PC.
- **전체 SP-07 IN_PROGRESS / P1 URL 검사 공개 BLOCKED.** 로컬 44/44 및 AWS 28/28은 각각의 실험 범위에만 적용한다. 테스트용 preview는 이미 삭제됐으므로 [명시적 preview 추가 검사기](../../aws_redirect_check.py)는 그 주소에서 재실행할 수 없고, 일반 AWS 검사기 기본 실행은 preview 없이 동작한다.
