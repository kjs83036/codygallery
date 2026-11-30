# absolute-local-001 — 실제 Cloudflare 절대 HTTPS 302·사설 DNS 목적지 차단

- 2026-11-30 KST, 개발 PC Linux Docker Desktop. [원시 결과](result.json) **12/12 PASS**, cleanup_confirmed=true. 범위: G-002/T-003, SP-07 07-A/C/D/E **부분 실증**. 실험 전 Git HEAD는 a2ceca0. 새 AWS 자원·실제 운영 DB·운영 인증/비밀을 사용하지 않았다.
- 소유한 Cloudflare 합성 프로젝트 codygallery-sp04-20261130a에 별도 preview 브랜치 sp07-absolute-20261130만 배포했다. [전용 규칙](../../fixtures/absolute-001/_redirects)의 /absolute-target은 기존 합성 V2의 **절대 HTTPS URL**로 HTTP **302 Location**을 반환한다.
- 로컬 Docker checker는 실제 public HTTPS 요청 후 절대 Location을 따라가 **공인→공인 2 hop**, 기존 gallery V2 fixture **본문 SHA256 일치 및 HTTP 200**을 확인했다. 동일 첫 hop을 다시 실제 호출하고 두 번째 소유 목적지 hostname의 **DNS 해석 결과만 이번에 생성한 접근 가능한 사설 canary IP로 통제**하자, 다음 TCP 연결을 만들기 전에 dns_non_global로 거부했다. 실험의 첫 hop HTTPS와 302 응답은 실제이지만 두 번째 DNS 응답은 주입한 합성 응답이며 외부 권한 DNS 조작이 아니다.
- 같은 Docker bridge의 사설 canary는 별도 정상 양성 대조 GET **1건만** 기록했고, **비허용 HTTP GET 0건**이었다. 검사 컨테이너와 canary는 비root, 읽기 전용 루트, Docker socket·클라우드 비밀 없음, capability 제거, no-new-privileges, 메모리/PID 제한, 호스트 포트 비공개를 확인했다. 검사기 직접 재실행 시 리다이렉트마다 hostname을 새로 검사한다.
- 이번 preview 배포 ID: 9b28d899-b254-4728-8dc7-30be3c28f24f. 실험 완료 후 **이 preview 하나만 삭제**, 별칭/고유 URL 각각 **HTTP 404** 재조회. 기존 합성 production V2는 **HTTP 200·동일 SHA256**, 기존 AWS EC2의 codygallery-sp01 Docker 1개만 동작, 기존 네트워크 bridge/host/none, Django /healthz/ **HTTP 200** 확인. 임시 로컬 Docker canary와 네트워크 잔존 0.

## 한계

- **PASS:** 공개 HTTPS 서버의 실제 절대 URL 302를 안전한 공인 목적지까지 따라가기; 동일한 실제 첫 hop에서 합성 사설 DNS 목적지 연결 전 거부; 소유 canary 수신 음성 대조.
- **NOT_RUN:** Cloudflare Pages가 직접 사설 IP로 향하는 redirect를 404 처리하므로 **공개 서버가 진짜 사설 IP 리터럴 Location을 반환하는 실HTTP 상황**은 재현되지 않았다. 사설 IP 리터럴/메타데이터 Location은 [회귀 검사](../../tests/test_absolute_redirect.py)에서만 합성 302로 사전 거부했다. 실제 공인 권한 DNS의 변조·타 VPC/LAN/metadata·IPv6 네트워크 egress 우회, 운영 앱/자격 경계 실증도 남았다.
- **AWS 동일 자원 제한 실행 BLOCKED** 상태 유지: 이전 도구 안전 검사 차단을 우회하지 않았다. 제품 URL 검사는 계속 공개 금지, **SP-07 IN_PROGRESS**.
