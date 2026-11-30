# owned-egress-003 — 소유 Cloudflare HTTPS와 자체 canary 네트워크 비교

- 일자: 2026-11-30 KST. [최종 원시 결과](result.json) **9/9 PASS**, `cleanup_confirmed=true`. 별도 Docker 목록 조회에서도 자체 컨테이너·네트워크 0건 확인.
- 비-Internal 독립 Docker bridge에서 한정한 최소권한 단발성 컨테이너(`--read-only`, `--cap-drop ALL`, `no-new-privileges`, 128MiB·64 PID)로 **사용자가 소유한** `codygallery-sp04-20261130a.pages.dev/gallery/`에 실제 HTTPS 요청. [SP-04 합성 V2](../../../sp-04/fixtures/v2/gallery/index.html)의 본문 SHA·길이와 3/3 일치. 시스템 HTTP proxy는 사용하지 않았다.
- 별도 `--internal` bridge에서 자체 canary를 기동하고 내부망에서 정상 GET 1회 대조 후 외부망 검사자가 canary의 컨테이너 IP에 3번 요청: 3/3 차단. canary 로그에는 양성 대조 GET 1개, 비허용 수신 GET 0개. 별도 네트워크·canary 최소권한 검사 2건 통과.
- [첫 실행](../owned-egress-001/result.json)은 5/9 FAIL: 공인 fixture 접근 HTTPError 3건과 로그 집계 실패. 다음 [실행 002](../owned-egress-002/result.json)은 공인 HTTPS 3/3 및 canary 차단 3/3 성공했으나 canary HTTP 로그가 stderr에 출력되는데 수집기는 stdout만 읽어서 8/9 FAIL. 이를 수정한 003에서 9/9 PASS. 최초 공인 HTTPError의 구체적 상태값은 첫 실행에서 수집하지 않아 원인을 확정할 수 없다.
- **한계:** 일반 Docker bridge는 모든 사설 주소·호스트 LAN·클라우드 metadata 경로를 차단하는 egress 보안 정책으로 검증되지 않았다. 이번 실험의 canary 한 경로는 차단됐지만, SSRF 우회·DNS 재바인딩·악성 redirect·IPv6·응답 상한·동시성 및 실제 AWS/로컬 운영 네트워크(07-F)는 NOT_RUN. 이 결과로 외부 사용자 URL 접속 기능을 공개하지 않는다.
