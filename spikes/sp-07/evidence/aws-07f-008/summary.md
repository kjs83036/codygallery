# aws-07f-001~008 — 기존 AWS EC2의 네임스페이스 제한 egress 실증

- 2026-11-30 KST, G-002/T-003/T-004 · SP-07 **07-F 부분 검증**. [008 원시 결과](result.json) **23/23 PASS**, cleanup_confirmed=true. canary 양성 대조 GET 1건, 비허용 GET 0건. 후속 SSH 확인에서 기존 codygallery-sp01 컨테이너 1개만 실행, Docker 네트워크는 기존 bridge/host/none만 존재, Django healthz **HTTP 200**.
- 이미 승인된 **서울 EC2 한 대**만 사용했다. 별도 AWS 자원·보안 그룹·운영 앱을 변경하지 않았다. 프로젝트 전용 SSH 키와 known_hosts를 확인하고, 서버에는 합성 실험 스크립트와 자체 Pages V2 fixture만 전송했다. 종료 후 테스트 Docker 컨테이너·네트워크와 서버의 임시 스크립트 디렉터리를 제거했다. 원래 캐시된 codygallery-sp01:aws-001 이미지만 재사용하고 호스트 포트 공개를 하지 않았다.
- 새 Docker bridge의 사설 canary는 정상 컨테이너의 GET 1회로 접근 가능했지만 검사 컨테이너에서 **3/3 거부**됐다. 검사 프로세스 netns가 호스트 netns와 다른지 확인한 후 nsenter로 **검사 netns의 OUTPUT에만** IPv4 기본 DROP·사설/링크로컬/metadata 범위 REJECT, IPv6 기본 DROP을 적용했다. 호스트 전체 iptables를 직접 바꾸지 않았다. 다만 임시 Docker 네트워크 생성·삭제 시 Docker 자체가 호스트 네트워크 규칙을 변경할 수 있다.
- 허용한 외부 사이트는 사용자 소유 Cloudflare Pages의 codygallery-sp04-20261130a.pages.dev/gallery/ 합성 V2뿐으로, **3/3 TLS/SNI·본문 해시 PASS**. 검사 컨테이너 안에서 직접 DNS 조회가 실패해 **AWS 호스트에서 미리 조회한 소유 도메인의 공인 IPv4**에만 연결했다. 임의의 학생 URL이나 실제 AWS metadata 엔드포인트에는 접근하지 않았다.
- 테스트 실행기는 비root·읽기 전용 루트·Docker socket 미마운트, AWS/Neon/Discord 관련 런타임 비밀 환경변수 없음, cap drop ALL·no-new-privileges, 검사 128MiB/64 PID·canary 64MiB/32 PID를 검사했다. 이는 운영 앱의 모든 권한·파일이 격리되었다는 증명은 아니다.

## 실패 및 수정 이력

| 실행 | 실제 결과 | 원인·조치 |
|---|---|---|
| [001](../aws-07f-001/result.json) | FAIL 1/1 | 일반 SSH 사용자의 proc 네임스페이스 조회 권한 거부. sudo -n stat 읽기 조회로 변경 |
| [002](../aws-07f-002/result.json) | FAIL 19/22 | canary·방화벽 검사 통과, 공인 HTTPS 3회 실패 |
| [003](../aws-07f-003/result.json) | FAIL 19/22 | HTTPS 실패를 dns_error로 분류 |
| [004](../aws-07f-004/result.json) | FAIL, 9개 검사까지 진행 | Docker 내장 DNS 허용 범위 변경 후 검사 작업 시간 초과 |
| [005](../aws-07f-005/result.json) | FAIL, 9개 검사까지 진행 | DNS 진단도 시간 초과 |
| [006](../aws-07f-006/result.json) | **PASS 23/23** | 소유 도메인을 AWS 호스트에서 미리 조회해 공인 IP에 연결 |
| [007](../aws-07f-007/result.json) | FAIL 10/11 | 검사 netns의 loopback 허용 후에도 직접 DNS 실패 |
| [008](result.json) | **PASS 23/23** | 검증된 IP 사전 고정 방식 복원 후 재검증 |

모든 실행에서 생성 자원 cleanup_confirmed=true를 확인했고, 실패 표본을 삭제하지 않았다.

## 판정과 다음 게이트

- **PASS (한정):** 승인된 AWS 후보의 별도 netns에서 공인 고정-IP HTTPS 3회 허용, 같은 bridge의 자체 사설 canary 3회 차단, 방화벽 규칙 존재, 최소권한·비밀/파일 경계 일부, 기존 앱 보존과 임시 자원 정리.
- **FAIL/미해결:** 검사 컨테이너의 **동적 DNS 조회가 기본 DROP 정책에서 실패**했다. AWS 호스트 사전 IP 조회는 DNS 재바인딩 방어 또는 실제 등록 URL의 이름 조회를 대신하지 않는다.
- **NOT_RUN:** 실제 원격 DNS 답변 전환·다단 redirect, 다른 LAN/VPC/metadata/IPv6 전범위의 네트워크 공격, AWS에서 10초·1MiB·동시 2개 및 취소 후 정리, 실제 로컬 이전 PC, 운영 비밀·DB의 완전한 접근 감사.
- **SP-07 전체 IN_PROGRESS, P1 외부 URL 검사 공개 BLOCKED.** 실제 DNS/redirect 및 07-A~E 전범위 AWS 검증 이후 07-F 최종 판정. 구현: [호스트 실행기](../../aws_07f_host.py), [격리 검사기](../../aws_07f_check.py).
