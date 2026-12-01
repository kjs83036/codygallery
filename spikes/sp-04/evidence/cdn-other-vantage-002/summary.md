# SP-04 독립 GitHub Runner의 수정 검증 — SEA 60/60 PASS (2026-12-01)

- [GitHub Actions 실행 #46578814402](https://github.com/kjs83036/codygallery/actions/runs/46578814402)는 보호된 `main` **`b45fdf56acb630725729dabaa9f035e7abaccf94`**, 상태 `completed/success`이며 읽기 전용 Cloudflare Pages 원격 검증 작업이 성공했다.
- [원시 CSV](sp04-independent-vantage-46578814402-1/responses.csv) · [원시 요약](sp04-independent-vantage-46578814402-1/responses.summary.json): 공급자 `CF-Ray` **SEA 60/60**, 기본 canonical 20/20 HTTP 200·안전 V2 정확 본문, 구 V1 고유 주소 20/20 HTTP 404, 최신 V2 고유 주소 20/20 HTTP 200·안전 V2 정확 본문. 네 경로×5회, 조회 변형(query 없음/nonce) 포함 **총 60/60 PASS**.
- Windows에서 배포된 합성 파일의 CRLF를 기대 바이트로 명시한 `--deployed-eol crlf`를 사용했다. 원격 응답은 임의 정규화하지 않고 정확한 원문과 대조했다. 기본 URL과 최신 V2 URL에서 이전 작품 marker/URL 재노출은 관측되지 않았다.
- [직전 첫 MSP 조회 #46578011749](../cdn-other-vantage-001/summary.md)는 기대 바이트 LF 불일치로 **20/60 FAIL**했고 이 이력을 보존한다. 첫 MSP 원시 응답은 구 V1 20/20 HTTP 404였고 V2 40/40 본문 SHA가 업로드 CRLF와 일치했다. 이번 SEA **실제 재실행 PASS**가 MSP의 첫 실패 이력을 소급 변경하지는 않는다.
- **판정:** 신규 격리 실험 `codygallery-sp04-1201safe`의 서울(ICN) 및 독립 GitHub Runner(SEA) 위치에서 구 배포 URL 404·안전 V2 유지 실측 PASS. 초기 MSP 원본 응답의 정확 SHA 사후 재분석도 일치. 하지만 실제 전역 모든 PoP/HIT·MISS·사용자 장치/서비스 워커/객체 경로 확인은 NOT_RUN이고, 별도 삭제 `t_verified-t0=80.469초`로 **제안 max 60초 기준 FAIL**은 변함없다. 기존 SP-10 증거용 Pages의 `aliases:null` 안전 제거는 계속 BLOCKED.
