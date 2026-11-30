# guarded-canary-001 — DNS·redirect·IP 고정과 시간/크기/동시성 경계

- 2026-11-30 KST, SP-07 07-A~E의 실험용 HTTP 검사기 일부. [요청기](../../guarded_http.py)와 [단위·로컬 소켓 회귀](../../tests)를 작성했다.
- [같은 Docker bridge의 자체 canary 결과](result.json): **7/7 PASS**, cleanup_confirmed=true. 사설 canary는 일반 HTTP 양성 대조에서 200으로 접근할 수 있었다. 가짜 DNS가 그 IP나 공인+사설 혼합 IP를 반환하면 검사기는 연결 전에 거부했다. 두 번째 hop에서 공인에서 사설로 DNS 응답이 바뀌는 경우도 거부했다. canary 수신 GET **1건은 양성 대조만**, 추가 비허용 GET **0건**. 호스트 포트 공개와 잔존 Docker 자원 0건.
- 네트워크 없는 테스트 및 소유 루프백 HTTP 서버를 사용한 pytest **44/44 PASS**: 사설/링크로컬·IPv4-mapped IPv6·멀티캐스트·예약 주소, 혼합 DNS, 비허용 URL 스킴·포트, 리다이렉트 각 hop의 DNS 재검증·최대 5회, 연결 IP 고정, 본문 1MiB 초과, 총 실행 시간 제한(느린 실제 HTTP 스트림), 동시 2개 상한.
- 최초 40개 단위 검증에서 Python is_global만으로는 **224.0.0.1 멀티캐스트를 허용하는 결함(39/40 FAIL)**을 발견했다. 멀티캐스트·예약·미지정 주소를 명시적으로 차단한 뒤 40/40, 실제 소켓 테스트 추가 뒤 최종 44/44 PASS.

## 소유 Cloudflare 실제 HTTPS 연결

| 증거 | 실행 환경·판정 |
|---|---|
| [guarded-public-001](../guarded-public-001/result.json) | Windows 실제 socket IP 고정 **0/3 FAIL**, 연결 정리 중 OSError |
| [guarded-public-002](../guarded-public-002/result.json) | Windows **0/3 FAIL**, WinError 10038로 원인 확인 |
| [guarded-public-003](../guarded-public-003/result.json) | HTTPConnection이 Connection: close 응답 후 닫은 소켓에 timeout을 다시 설정하지 않게 수정, Windows **3/3 PASS** |
| [guarded-public-004](../guarded-public-004/result.json) | 최소권한 Docker **3/3 PASS** |
| [guarded-public-005](../guarded-public-005/result.json) | read1 시간 경계 보완 후 Windows **3/3 PASS** |
| [guarded-public-006](../guarded-public-006/result.json) | 동일 수정 후 최소권한 Docker **3/3 PASS** |

- 실제 대상은 사용자 소유 Cloudflare Pages의 codygallery-sp04-20261130a.pages.dev/gallery/ 단일 URL에 있는 **안전한 합성 V2**뿐이다. 성공한 각 응답 HTTP 200, **164바이트**, 로컬 fixture SHA 일치, redirect 0회, 요청별 DNS 1 hop. 검증한 공인 IP로 직접 연결하고 원래 호스트 이름으로 TLS 서버 인증·SNI를 검증했다. 시스템 프록시는 사용하지 않았다.
- Docker는 python:3.12-alpine 단발 컨테이너에서 read-only rootfs, capability 전부 제거, no-new-privileges, 128MiB 및 64 PID 한도로 실행했다. 코드·fixture의 읽기 전용 bind mount와 결과 폴더 쓰기 권한만 부여했다. --rm으로 종료·제거했고 다른 Docker 자원은 변경하지 않았다.

## 합격 범위와 남은 차단

- **부분 PASS:** 소유 fixture의 공인 HTTPS, DNS·redirect 정책의 합성 거부, 동일 bridge canary 실수신 검증, 1MiB·시간·동시 2개 상한. 검사 코드는 P0 실험용이며 아직 운영 제품/사용자 URL 검사에 연결하지 않았다.
- **NOT_RUN:** 실제 DNS 서버의 공인↔사설 답변 전환, 악성 원격 서버의 실제 다중 redirect, 다른 사설망/호스트 LAN/metadata/IPv6의 네트워크 정책 차단, 운영 비밀·DB/파일 접근 통제, 취소/중단 후 정리, AWS 후보 07-A~E 전체 재현(07-F).
- **운영 공개 BLOCKED:** 일반 Docker bridge는 모든 private egress를 차단하지 않는다. 독립적인 방화벽/egress 정책과 실제 배포 경계의 canary 증거 및 URL 판정 정책이 필요하다. 기존 Cloudflare·Neon·AWS·학생 데이터는 수정하지 않았다.
