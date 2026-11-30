# github-actions-001 — 읽기 전용 실제 GitHub CI 실행·합성 후보 SHA 검증

- 확인일: 2026-11-30 KST, GitHub Actions [실행 #46432904950](https://github.com/kjs83036/codygallery/actions/runs/46432904950). 저장소: kjs83036/codygallery, 브랜치 feat/sp-01-cloud-spike, **테스트된 HEAD bdcdb036228cfce2b20e9ae9f84ea5275edf74e0**, 이벤트 push, GitHub API run.status=completed, conclusion=success.
- 실제 required-tests 작업 ID **141897080178**: checkout·Python setup·의존성 설치·SP-03/04/09/10 단위 테스트·격리 HTTP 롤백 리허설·증거 업로드 모두 성공. GitHub job 로그의 pytest 결과 **222 PASS / 2 SKIP (13.71초)**, 실제 HTTP 리허설 **15/15 PASS**, cleanup=true. 로컬 Windows 결과 223 PASS/1 SKIP와 플랫폼별 결과를 혼동하지 않는다.
- 실제 candidate-only 작업 ID **141897468850**: 선행 required-tests 작업 성공 뒤 실행, GitHub job.status=completed, conclusion=success. CLI가 출력한 합성 후보 **commit bdcdb036228cfce2b20e9ae9f84ea5275edf74e0**, **artifact_sha256 5fbfaf91d057b480da2acf715b09f5321fc34674d1f5351a69b854ace8621a4a**.
- GitHub artifact metadata: 임시 smoke 결과 **sp10-local-smoke-46432904950-1**, ID **15385596386**, candidate ZIP **sp10-synthetic-candidate-46432904950-1**, ID **15385576409**. 만료/보존 설정은 7일. GitHub API 확인 당시 두 artifact 모두 존재(expired=false).
- 별도 검증: 로컬 gh 인증이 **active=true, state=success, tokenSource=keyring**인 것을 필수 읽기 전용 점검으로 확인했다. 해당 GitHub 후보 ZIP을 **일회용 임시 폴더로 직접 다운로드**하고 정확한 세 파일(candidate.json, catalog.json, index.html)만 들어 있음을 확인했다. 파일 바이트에서 다시 계산한 **SHA-256 산출물 digest가 GitHub 작업 로그와 manifest의 digest에 일치**, manifest commit도 GitHub run HEAD와 일치했다. temp 폴더는 실행 종료 시 정리했다.

## 범위와 차단

- 이는 **실제 GitHub 원격 CI의 테스트/합성 아티팩트 생성 PASS**이며, Cloudflare/AWS 서비스에 코드를 배포하지 않았다. 실행한 workflow는 contents:read만 있고 비밀·provider 배포 작업이 없다.
- CI 테스트를 통과한 GitHub 커밋은 위 bdcdb03이다. 이 결과 문서를 저장하기 위해 이후 새 커밋을 만들면 그 문서는 해당 실행의 tested HEAD와 같지 않다. 실제 배포 시에는 대상 HEAD로 **새 CI 실행과 SHA 재검증**이 필요하다.
- 보호 브랜치 필수 검사 강제 여부, 공급자의 CI 우회 자동 배포, 실제 Django 보안/스키마 롤백·CDN 재노출, 외부 장애 감지·Discord 알림은 **NOT_RUN**. SP-09 독립 백업 저장소/영구 KEK 등 잔여 게이트도 해소되지 않았다. SP-10 전체 **IN_PROGRESS**.
