# SP-10 — 합성 CI·불변 배포 후보·롤백 안전성 검증

- 기준: [기술 검증 10-A~D](../../docs/TECHNICAL_VALIDATION.md), [P0 축소 실행계획](../../docs/P0_EXECUTION_PLAN.md), [SP-03 발행](../sp-03/RESULT.md), [SP-04 안전 차단](../sp-04/RESULT.md), [SP-09 복구](../sp-09/RESULT.md).
- **IN_PROGRESS**: P0 합성 로컬 릴리스 게이트와 GitHub Actions 후보 생성만 구현한다. 실제 Cloudflare/AWS 배포, 운영 Django/Discord/Neon, 실제 데이터·키·환경변수, 비밀값 접근, live 롤백은 하지 않는다.

## 실험 구현

- [release_gate.py](release_gate.py): 필수 CI 검사 3개(unit, security, safety) 중 실패·건너뜀·미실행이 있으면 후보 활성화 차단. 신뢰된 Git HEAD와 CI 영수증의 SHA-40, 산출물 SHA-256 및 파일 바이트 일치, 스키마 버전 범위·안전 sequence·차단 URL을 점검한다. 이전 활성본이 있으면 격리 폴더의 불변 아티팩트를 재확인한 뒤 **활성 포인터 한 파일만 원자 교체**한다. 이 구현은 **CI 영수증의 공급자 서명·진위를 자체 검증하지 않고 호출자가 검증해 제공했다는 전제**이므로 운영 배포 게이트가 아니다.
- [run_rehearsal.py](run_rehearsal.py): 127.0.0.1 임시 HTTP 서버에서 새 아티팩트의 페이지·카탈로그·직접 과거 경로 접근을 smoke test하고, 차단 상태가 갱신되면 최신 버전이 올 때까지 503으로 유지한다. 실패/건너뛴 CI·잘못된 HEAD·오래된 안전 상태·비호환 스키마·점검 모드를 검증한다. **CI 영수증은 합성 값**, 차단 상태도 해당 프로세스 메모리로서 실제 영구 원장이나 CDN 통제가 아니다.
- [GitHub 합성 CI](../../.github/workflows/sp10-synthetic-ci.yml): 리포지토리 읽기 전용 권한으로 SP-03/04/09/10 합성 회귀를 실행하며, **필수 테스트가 성공한 경우에만** [ci_candidate.py](ci_candidate.py)가 체크아웃 SHA에 결속한 합성 HTML/JSON/manifest를 만든다. 후보는 GitHub Actions artifact로 7일 보관하되 **Cloudflare/AWS로 배포하지 않는다**. 실제 CI 실행 여부/보안 브랜치 보호는 별도로 확인한다.

## 운영 전 미충족

- 10-A: [GitHub 원격 CI 실행·후보 ZIP 재검증](evidence/github-actions-001/summary.md)에서 run/커밋/합성 산출물 digest 일치를 확인했다. 단, 운영 배포 시스템의 보호 브랜치 필수 검사 강제/배포 차단, 공급자 자동 배포의 CI 우회 여부는 별도 검증이 필요하다.
- 10-B: 실제 Django check --deploy, HTTPS/보안 설정·비밀 관리·Dependabot 도입 및 운영 환경 검증 미실행.
- 10-C: 실제 폐기 가능한 Cloudflare/AWS 후보 환경에서 최신 안전 상태를 유지하는 배포·이전 배포/고유 URL·schema rollback·점검 복귀 실증 미실행. 로컬 합성 503은 실제 CDN의 과거 URL 차단 증거가 아니다.
- 10-D: 외부에서 앱 OFF를 발견하는 모니터, Discord 알림 전달/중복·실패, 무료 한도 알림·사고 대응은 미실행.

[실측 결과](RESULT.md), [검증 원시 로그](evidence/local-release-002/result.json).
