# SP-04 다른 CDN 위치(MSP) 최초 검증 실패와 배포 바이트 차이 조사 (2026-12-01)

- [GitHub Ubuntu Actions #46578011749](https://github.com/kjs83036/codygallery/actions/runs/46578011749): 원본은 `completed/failure`, **20/60 PASS**이며 이 실패를 지우거나 60/60 PASS로 소급하지 않는다. [원시 Runner CSV](sp04-independent-vantage-46578011749-1/responses.csv) 및 [원래 요약](sp04-independent-vantage-46578011749-1/responses.summary.json)을 그대로 보존한다.
- Cloudflare `CF-Ray`에 기록된 지역은 **MSP 60/60**. 이전 Windows 로컬 [ICN 60/60](../cdn-gated-removal-003/summary.md)과는 다른 공급자 네트워크 경로가 확인됐다. MSP에서도 과거 V1 고유 URL은 네 경로×5회 **20/20 HTTP 404**였고, 기본·최신 V2 URL은 모두 HTTP 200이었다.
- **검증 실패 원인 확인:** V2의 기본·최신 경로 40건은 `safe_fixture_mismatch`였지만 각 HTTP 응답 SHA-256과 응답 길이는 Windows에서 실제 업로드한 **CRLF 원본**과 40/40 정확히 일치했다. GitHub Ubuntu 체크아웃은 동일한 Git 소스의 **LF 바이트**를 기대값으로 사용해 네 파일 모두 1바이트씩 달랐다. 이 차이는 기존 안전 파일이 오염되거나 V1이 다시 공개됐다는 증거가 아니다.
- [원시 SHA의 독립 오프라인 비교](offline-digest-analysis.json)는 GitHub 원본 CSV 각 행의 SHA와 배포 시점 Windows CRLF fixture를 정확히 대조해 60/60 일치함을 확인했다. 이는 **저장된 기록의 재분석**이며 새로운 네트워크 요청 또는 재실행 PASS가 아니다. 원본 Run 실패 판정은 그대로 보존한다.
- [검증기](../../cdn_gate_probe.py)에 `--deployed-eol crlf` 옵션을 추가해 **이번 소유 격리 프로젝트**의 업로드 당시 CRLF 바이트를 하나의 기대값으로 고정한다. 응답 본문을 임의 정규화하거나 LF/CRLF 둘 다 허용하지 않으며, 기존 기본 `checkout` 검증은 유지한다. [GitHub 읽기 전용 workflow](../../../../.github/workflows/sp04-cdn-readonly-cross-vantage.yml)에 이 옵션을 명시하고 경계 회귀를 추가했다.
- **잔여:** 수정된 workflow의 MSP 및 타 위치 실제 재실행, 캐시 HIT/MISS, 여러 지리적 PoP 전체 검증, 서비스 워커·이미지 스토리지·운영 경로는 별도 증거가 필요하다. 기존 SP-10 증거 Pages의 `aliases:null` 삭제 차단과 SP-04의 **60초 기준 FAIL(80.469초 최초 완전 확인)**은 유지한다.
