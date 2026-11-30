# aws-rebind-001 — AWS 실제 HTTPS 302 후 제어 DNS 공인→사설 전환·취소

- 2026-11-30 KST, 목표 G-002/T-003/T-004, SP-07 07-B/C/E/F **부분 검증**. [원시 결과](result.json): **26/26 PASS**, cleanup_confirmed=true. 소유한 기존 서울 EC2 한 대만 사용했다. 기존 codygallery-sp01과 AWS 제어면·보안 그룹·호스트 iptables를 직접 변경하지 않았다.
- HTTPS 첫 hop: 본인 Cloudflare 무료 실험 프로젝트 codygallery-sp04-20261130a의 **이번 테스트 전용 preview** sp07-rebind-20261130에서 /safe302가 **실제 HTTP 302**를 반환했다. 첫 제어 DNS 응답은 미리 조회·검증한 이 사이트의 공인 IPv4이며, IP로 직접 연결하면서 원래 hostname을 TLS SNI/인증에 사용했다.
- 다음 hop: 같은 hostname에 대한 **새 실제 UDP DNS 패킷 질의**에서 응답이 **이번에 생성한 사설 canary IP**로 바뀌었다. 이름별 DNS 재검증이 dns_non_global을 내고 **두 번째 TCP 연결 전에 거부**했다. 별도 DNS 컨테이너 로그에 public, private이 순서대로 **정확히 2개** 기록됐고, 사설 canary 로그의 GET **1건은 정상 양성 대조만**, 비허용 GET **0건**이었다.
- 검증 경계: 통제 DNS는 Docker 동일 bridge의 **UDP 5353**에서 소유 fixture 이름 하나만 답변했다. 검사 컨테이너의 독립 netns에 DNS IP/UDP 5353만 예외로 열고 다른 사설·링크로컬 범위는 REJECT, IPv4 기본 DROP 및 IPv6 기본 DROP을 유지했다. 세 차례 직접 사설 canary TCP 연결도 거부됐다. **DNS 패킷은 실제지만 공인 인터넷의 권한 있는 DNS 서버를 변경한 실험은 아니다.**
- 실행기: 비root, 읽기 전용 루트, Docker socket/실제 비밀 환경변수 없음, capability 전체 제거·no-new-privileges 및 메모리/PID 상한, 호스트 포트 공개 0. 별도 취소 대상 컨테이너를 실행하고 강제 종료해 **컨테이너 제거·호스트 PID 소멸**을 확인했다.

## Cloudflare 및 AWS 자원 정리

- 실험 미리보기 배포 ID: d38b3c18-f2e4-4aaa-8176-107038b2c4e9. 오직 이 preview 배포만 삭제했고, **별칭/고유 URL 각각 HTTP 404**를 확인했다. 기존 운영 합성 V2 gallery는 **HTTP 200 및 원래 SHA256 일치**. Cloudflare 프로젝트·운영 V2는 보존했다.
- AWS의 전용 canary/DNS/checker/cancel 컨테이너와 네트워크, 업로드한 임시 소스 디렉터리까지 제거했다. 후속 SSH에서 **기존 codygallery-sp01만 실행**, 기존 네트워크 bridge/host/none만 존재, /healthz/ HTTP **200**을 확인했다. 새 EC2·이미지·유료 리소스·실제 학생 데이터 사용 없음.

## 한계 및 남은 게이트

- **부분 PASS:** 실제 허용 HTTPS 302와 별도 제어 DNS의 공인→사설 전환, 다음 hop TCP 차단, kernel namespace의 지정 사설 canary 차단, 테스트 작업 강제 중단·정리.
- **NOT_RUN:** 일반 인터넷의 외부 권한 DNS 변경/캐싱과 다중 A/AAAA, 실제 absolute redirect의 사설 호스트 대상, 다른 VPC/LAN/IPv6/metadata 경로의 독립 공격 및 네트워크 정책 우회, 운영 DB/자격·프로덕션 통합.
- **SP-07 전체 IN_PROGRESS, P1 사용자 URL 접속 검사 공개 BLOCKED.** 실행기는 [aws_rebind_host.py](../../aws_rebind_host.py), [aws_rebind_check.py](../../aws_rebind_check.py), [owned_rebind_dns.py](../../owned_rebind_dns.py). 이는 안전성 검증용 코드이며 운영 URL 검사기로 곧바로 사용하지 않는다.
