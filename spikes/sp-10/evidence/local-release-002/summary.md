# local-release-001/002 — 합성 CI 후보·안전 롤백·실제 로컬 HTTP smoke

2026-11-30 KST, G-002/T-003, SP-10 10-A/10-C **로컬 P0 부분 검증**.

- [최초 001 결과](../local-release-001/result.json): **14/15 PASS, 1 FAIL**. 차단 URL을 포함한 과거 공개본 활성화는 정확히 거부했지만, 테스트가 오류를 safety_rollback으로 기대한 반면 실제로는 blocked_url_reexposed를 우선 반환했다. 거부 조건 판정을 분리하여 수정했다.
- [최종 002 원시 결과](result.json): **15/15 PASS**, 실제 127.0.0.1 임시 HTTP 요청에서 정상 HTML/카탈로그 200·응답 바이트 SHA 일치, 과거 직접 경로 404, 안전 세대 갱신/삭제 URL 차단 시 503, 안전한 새로운 후보 활성화 시 200, 롤백·CI 실패·테스트 SHA 불일치·스키마 비호환 배포 거부, 점검 상태 503 후 회복. 임시 디렉터리·HTTP 리스너 자동 정리 확인.
- [단위 회귀](../../tests/test_release_gate.py)는 필수 테스트 누락/실패/건너뜀·CI/manifest/commit/아티팩트 SHA 부조화·파일 변조/임의 추가·HTML/catalog 불일치·스키마/안전 rollback·손상 활성 포인터·로컬 잠금 등에 대한 **36 PASS**. [합성 CI 후보 생성](../../tests/test_ci_candidate.py) **3 PASS**, [읽기 전용 workflow 보안 계약](../../tests/test_ci_workflow_policy.py) **3 PASS**.
- SP-03/04/09/10 통합 Python 단위 **223 PASS / 1 SKIP**(Windows symlink 권한 미허용, 기존 SP-09 테스트). CI 작업의 실제 실행/결과는 별도 기록하며, 로컬 합성 CI 영수증을 GitHub가 확인한 진짜 테스트 증명으로 오인하지 않는다.
- [로컬 합성 후보 manifest](../local-ci-candidate-001/candidate.json)는 당시 Git HEAD에 SHA-40으로 결속한 예제 아티팩트이고, 실제 제품 빌드나 운영 배포 후보가 아니다.

## 미검증

- 로컬 HTTP 503·404만으로 Cloudflare의 이미 발행된 별도 고유 URL, CDN cache, 사용자에게 전달된 사본을 회수할 수 없다. SP-04의 실제 공개·삭제 차단 게이트를 대체하지 않는다.
- CI 영수증을 실험 코드가 임의 생성하므로 **provider run 신뢰, 보호 브랜치 필수 검사, 실제 deploy job의 CI 강제 및 체크한 commit/digest 정합성은 NOT_RUN**. 실제 Django/OAuth/Neon/Cloudflare/AWS·schema migration·알림·외부 앱 OFF 검증도 NOT_RUN. SP-09 오프호스트 잔여 BLOCKED 유지.
