# ipv6-internal-001~003 — 개발 PC 이중 스택·합성 DB 내부망 격리

- 일자: 2026-11-30 KST. 범위: SP-07 07-B/D/F의 **로컬 Docker Desktop 실험**. [최종 원시 결과](result.json): **26/26 PASS**, cleanup_confirmed=true. 앞선 [001](../ipv6-internal-001/result.json) 20/20 PASS와 [002](../ipv6-internal-002/result.json) 25/25 PASS를 보존했다.
- Docker Desktop의 별도 internal+IPv6 bridge 두 개를 만들고, 첫 네트워크에만 **자체 IPv4/IPv6 HTTP canary 및 합성 TCP 5432 fixture**를 실행했다. canary는 비root UID, 읽기 전용 루트, 모든 capability 제거, no-new-privileges, 메모리/PID 제한, 호스트 포트·마운트/실제 클라우드 비밀 없음으로 실행했다.
- **양성 대조:** canary와 같은 내부망에서는 IPv4 포트 8765와 IPv6 포트 8766의 실제 HTTP GET 각각 한 번 성공(200/정확한 본문). 합성 TCP 5432도 같은 네트워크에서 자체 마커를 반환했다.
- **음성 대조:** 완전히 다른 내부망에서 실제 TCP 연결을 IPv4 3회·IPv6 3회·합성 DB 3회 시도하여 **모두 연결 거부**를 확인했다. canary 수신 HTTP GET은 정상 양성 대조 **2건만**, 합성 DB 연결 수신은 **정상 대조 1건만** 기록돼 비허용 수신 0건으로 확인했다.
- IP 검증기는 현재 Docker가 배정한 **IPv6 ULA 및 IPv4 사설 IP**를 거부했다. 실제로 접속하지 않고도 메타데이터 유사 IPv4 169.254.169.254, IPv6 링크로컬·매핑된 메타데이터 주소·멀티캐스트의 DNS 결과를 거부했다. AWS의 실제 metadata 엔드포인트를 호출하거나 네트워크 규칙을 바꾼 사실은 없다.
- 모두 **일회용 네트워크·컨테이너만** 생성하고 정리한 뒤 Docker 조회에서 잔존 0개를 재확인했다. 기존 서울 AWS EC2는 읽기 전용 확인만 실행했고 원래 codygallery-sp01 하나가 정상 동작했으며 /healthz/ **HTTP 200**을 확인했다.

## 한계 및 남은 게이트

- **부분 PASS:** 로컬 Docker 내에서 IPv4·IPv6 이중 스택과 다른 내부망의 소유 canary/합성 DB 차단 및 직접 IP 수준 사전 거부. 실제 데이터베이스는 사용하지 않았다.
- **NOT_RUN:** AWS 동일 IPv6·다중 VPC/LAN·실제 metadata/DB/비밀 접근 감사, 공인 주소를 허용하면서 동시에 다른 IPv4·IPv6 대역을 kernel egress로 차단하는 완전한 제품 실행기, 실서비스 기능 연결 및 이전 PC 재현.
- **BLOCKED (기존 상태 유지):** AWS의 동일 자원 한도 실험은 앞선 도구 보안 통제에서 실행이 차단됐다. 다른 명령으로 재시도하거나 권한을 우회하지 않는다.
- **SP-07 전체 IN_PROGRESS / 외부 사용자 URL 검사 공개 BLOCKED.** 실행기: [run_ipv6_canary.py](../../run_ipv6_canary.py), 회귀: [test_ipv6_canary.py](../../tests/test_ipv6_canary.py).
