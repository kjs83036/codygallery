# SP-07 결과 — 진행 중

## limits-local-003 — 현 소스 자원 상한 재확인 (2026-12-02 KST)

- [원시 결과](evidence/limits-local-003/result.json) · [실행 조건](evidence/limits-local-003/summary.md): 개발 PC Linux Docker에서 비root, read-only, 네트워크 없음, 메모리 96MiB, PID 32개를 적용해 소유 루프백 fixture로 **10/10 PASS**. 1MiB 선언/스트림 초과, 느린 응답, 10초 초과 판정, 동시 2개와 초과 거부·슬롯 회복을 재현했다.
- **AWS 실제 동일 실행 BLOCKED 유지.** 로컬 상한 재검증만으로 AWS 07-F, DNS 전범위 격리, 강제 작업 종료 또는 운영 공개를 승인하지 않는다.

## absolute-local-001 — 실제 절대 HTTPS 302·사설 DNS 목적지 차단 (2026-11-30 KST)

- [최신 실측](evidence/absolute-local-001/summary.md) · [원시 결과](evidence/absolute-local-001/result.json): 소유 Cloudflare preview가 실제 절대 URL 302를 반환, Linux Docker가 실제 공인→공인 HTTPS **2 hop·V2 SHA 일치**를 검증했다. 별도 검사에서 1차 실제 HTTPS 302 이후 목적지 DNS를 소유 사설 canary IP로 통제하자 **2차 소켓 생성 전 차단**, canary 비허용 GET **0건**, **12/12 PASS**, 임시 Docker 자원 정리 PASS.
- preview만 삭제해 별칭·고유 URL **각각 404**, 기존 V2 **HTTP 200/SHA 일치**, 기존 AWS 앱 **healthz 200**. 관련 절대 Location·사설 DNS 리터럴 회귀는 [테스트](tests/test_absolute_redirect.py)에 추가했다.
- **한계:** 사설 목적지 주소가 직접 기재된 **실제 외부 HTTP Location**과 외부 권한 DNS 변조는 미실행(합성 회귀만 성공). AWS IPv6/metadata/전체 격리와 동일 자원 제한 **BLOCKED**는 유지, P1 등록 URL 검사 공개 금지.

## ipv6-internal-001~003 — 로컬 IPv6/IPv4·합성 DB 네트워크 격리 (2026-11-30 KST)

- [최종 003 원시 결과](evidence/ipv6-internal-003/result.json) · [범위·증거](evidence/ipv6-internal-003/summary.md): 개발 PC Docker 내부망 두 개에 대해 실제 IPv4·IPv6 HTTP 및 소유한 합성 TCP 5432 fixture의 양성 대조 **3건 성공**, 서로 다른 내부망의 TCP **9회 거부**, 금지 IP 사전 차단·비root/무비밀/무호스트 포트 및 수신 로그 검사 포함 **26/26 PASS**. HTTP canary 정상 GET 2건·합성 DB 정상 연결 1건 외 비허용 수신 0, 모든 임시 Docker 리소스 정리.
- 이전 [001 20/20](evidence/ipv6-internal-001/result.json), [002 25/25](evidence/ipv6-internal-002/result.json)도 보존했다. AWS 기존 Django 읽기 전용 health 확인 HTTP 200, 기존 컨테이너 1개 실행을 확인했으며 AWS에는 새 인스턴스·컨테이너를 만들지 않았다.
- **전체 SP-07 IN_PROGRESS:** 이는 개발 PC의 Docker 내부망 **분리 효과**를 측정한 것이고 AWS 네임스페이스 전반·metadata/실제 DB/호스트 파일·운영 연결 검사까지 보장하지 않는다. AWS 자원 제한 재현은 기존 도구 보안 통제로 **BLOCKED** 유지.

## aws-rebind-001 및 limits-local-001/002 — 제어 DNS 재바인딩·자원 제한 (2026-11-30 KST)

- [AWS 원시 결과](evidence/aws-rebind-001/result.json) · [실증 상세](evidence/aws-rebind-001/summary.md): 기존 서울 EC2의 별도 제어 UDP DNS 서버가 실제 소유 Cloudflare HTTPS 302 전·후 **공인 IP → 자체 사설 canary IP**로 응답을 바꿨다. 검사기는 두 번째 TCP 연결 전에 거부했고 canary 비허용 GET 0건, DNS 응답 순서 정확히 2건 확인. **AWS 26/26 PASS**, 별도 작업 강제 종료 시 컨테이너·프로세스 제거 검증, 임시 네트워크 정리. preview alias/고유 URL 삭제 후 각각 404, 기존 V2 200·SHA 일치, 기존 Django healthz 200.
- [Linux Docker 로컬 제한 검증](evidence/limits-local-002/summary.md): 초기 기본 root 실행 9/10 FAIL을 비root UID로 수정한 후 최종 **10/10 PASS**. 실제 느린 HTTP 마감, 1MiB 초과 선언/스트림, 실제 시계 10초, 동시 2건·초과 거부·슬롯 회복 확인.
- **AWS 동일 제한 실험 BLOCKED:** 도구의 보안 통제가 일회용 AWS Docker 실행을 차단했다. 원격 실행은 NOT_RUN이고 자체 업로드 소스는 정리했다. 제어 UDP DNS는 공인 인터넷의 권한 DNS 변경이 아니며, 별도 VPC/LAN/metadata/IPv6 경계·운영 비밀·프로덕션 통합과 절대경로 사설 redirect는 미완료. **SP-07 전체 IN_PROGRESS / P1 사용자 URL 검사 공개 BLOCKED** 유지.

## aws-dns-001/002 및 aws-07f-009/010 — 실제 DNS·Cloudflare redirect (2026-11-30 KST)

- [DNS 원인·증거](evidence/aws-dns-002/summary.md): 기존 EC2의 단일 VPC DNS 서버 TCP/UDP 53만 검사 netns의 예외로 적용해 **10/10 진단 PASS**, 실제 iptables 패킷 카운터 증가. DNS 예외 외 사설/링크로컬/metadata 차단과 IPv6 기본 DROP 유지.
- [AWS 009 결과](evidence/aws-07f-009/result.json): **25/25 PASS**, 검사 컨테이너 **직접 DNS**와 IP 고정·TLS 소유 V2 HTTPS 3/3, 같은 bridge canary 차단 3/3, 무비밀/최소권한·자원 정리. [AWS 010 결과 및 Cloudflare 삭제 검증](evidence/aws-07f-010/summary.md): 동일 AWS 경계 **28/28 PASS**, 실제 소유 preview 정상 302, 반복 redirect 제한, 1MiB+1 응답 차단 3건 추가. preview 배포만 삭제 후 별칭/고유 URL 404, 기존 production V2 200·SHA 일치, 기존 Django healthz 200.
- **전체 SP-07 IN_PROGRESS:** Cloudflare는 사설 IP 목적지 preview 리다이렉트를 404 처리했으므로 실제 악성 redirect 차단은 NOT_RUN. 실제 DNS 답변 변경, AWS 자원·취소/동시성·독립 metadata/LAN, 운영 비밀/DB·향후 로컬 PC 게이트도 남았다. **P1 등록 URL 외부 검사 공개 BLOCKED**.

## aws-07f-001~008 — 기존 서울 EC2 07-F 부분 실증 (2026-11-30 KST)

- [최종 008 결과](evidence/aws-07f-008/result.json)와 [실패·안전 경계](evidence/aws-07f-008/summary.md): 기존 서울 EC2 한 대에서 검사 컨테이너의 전용 netns만 제한하여 **23/23 PASS**. 사용자 소유 Cloudflare 합성 V2 고정-IP HTTPS **3/3**, 같은 네트워크의 자체 사설 canary **3/3 거부**, 비허용 canary GET 0, IPv4/IPv6 출력 규칙·비root/읽기 전용/무비밀·호스트 소켓 미마운트 확인. 기존 Django healthz HTTP 200, 임시 Docker 자원과 서버 임시 소스 제거.
- 초기 권한 오류와 DNS 실패·시간 초과를 [001~005/007](evidence/aws-07f-008/summary.md)에 보존했다. **검사 컨테이너 자체의 DNS 조회는 해결되지 않아** AWS 호스트에서 해당 소유 사이트의 공인 IPv4를 사전 조회했다. 따라서 실제 DNS·redirect·전 LAN/VPC/metadata 차단 및 07-A~E 전체의 **AWS 최종 07-F 합격은 NOT_RUN/미충족**. SP-07 전체 IN_PROGRESS, 등록 URL 검사 공개 BLOCKED 유지.

## guarded-canary-001 / guarded-public-001~006 — DNS 고정·우회·상한 검증 (2026-11-30 KST)

- [종합 증거](evidence/guarded-canary-001/summary.md): 비공인·IPv4-mapped IPv6·멀티캐스트·혼합 DNS 거부, 리다이렉트마다 공인 IP 재검증과 직접 연결, 최대 5회 redirect·1MiB 응답·10초·동시 2개 제한의 실험용 요청기. pytest **44/44 PASS**(실제 소유 루프백 HTTP의 느린/과대 응답 포함).
- [자체 canary 7/7 PASS](evidence/guarded-canary-001/result.json): 같은 bridge에서 일반 HTTP는 canary에 도달했지만 요청기는 사설 DNS·혼합 DNS·두 번째 hop의 사설 DNS 변경을 연결 전에 거부했다. canary 양성 대조 GET 1건, 비허용 GET 0건. 자원 정리 PASS.
- [소유 Cloudflare HTTPS](evidence/guarded-public-006/result.json): 최종 Windows와 최소권한 Docker에서 **각 3/3 PASS**, 정확한 V2 fixture SHA 일치. Windows 최초 socket 정리 OSError로 **0/3 FAIL 두 번**, 멀티캐스트 주소 허용 결함을 수정한 뒤 재검증했으며 최초 실패 증거는 보존했다.
- **부분 PASS / 전체 IN_PROGRESS:** 실제 DNS rebind/redirect 원격 재현, 전 사설망/metadata/IPv6 네트워크 차단, 운영 비밀/DB·파일 권한, 중단 후 정리 및 AWS 후보 07-F는 NOT_RUN. 일반 Docker bridge와 앱 IP 검사만으로 운영 방화벽을 충족하지 못하며, P1 외부 URL 검사 공개 BLOCKED 유지.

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
