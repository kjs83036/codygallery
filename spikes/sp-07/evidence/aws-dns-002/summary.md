# aws-dns-001/002 — AWS Docker 검사 네임스페이스의 DNS 전달 경로

- 2026-11-30 KST. 소유한 Cloudflare Pages 도메인의 이름 조회만 사용했다. 기존 서울 EC2, 기존 이미지, 일회용 Docker 네트워크·검사 컨테이너에서 실행했다. 기존 Django나 호스트 방화벽 정책을 직접 변경하지 않았다.
- [첫 진단](../aws-dns-001/result.json)은 **IN_PROGRESS**: 필터 기본 DROP에서도 Docker 내장 DNS 주소(127.0.0.11)만 허용하면 조회 시간 초과, loopback 인터페이스 추가 허용만으로도 실패. 포트 53을 임시로 넓게 허용하면 이름 조회는 복구됐지만 이 상태는 운영 정책에 채택하지 않았다. Amazon 링크로컬 DNS 주소만 허용해도 실패했다.
- EC2 호스트의 읽기 전용 resolv.conf 조회에서 **단일 RFC1918 VPC DNS 서버**를 확인했다. 실제 통신 목적지를 특정하기 위해 **그 서버의 TCP/UDP 53만** 검사 네임스페이스에서 예외로 추가하고, 나머지는 기본 DROP을 유지했다.
- [두 번째 진단 원시 결과](result.json): **10/10 PASS**, 해당 VPC DNS 예외에서 조회 성공 및 iptables 매칭 패킷 카운터 증가. 차단 상태였던 DNS 사례는 **예상된 차단을 검증한 진단 성공**으로 판정했고 원시 detail도 남겼다. AWS metadata 목적지를 DNS 예외로 등록하지 않았고 cleanup_confirmed=true.
- 이 예외를 동일 기존 EC2의 [AWS 07-F 009](../aws-07f-009/result.json)에 적용해 **검사 컨테이너 자체 DNS → 공인 주소 검증 → 직접 HTTPS 연결 25/25 PASS**를 확보했다. [010](../aws-07f-010/summary.md)에서는 실제 소유 미리보기 302·반복·과대 응답으로 범위를 늘렸다.
- **한계:** 하나의 AWS VPC DNS 경계에서의 성공이다. 다른 리전/VPC/서버의 Resolver 구성이 같다는 가정 금지. 실제 DNS 재바인딩으로 공인→사설 응답이 전환되는 통합 시나리오, 독립 egress 거부, 운영 인증·권한은 아직 NOT_RUN.
