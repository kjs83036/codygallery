# SP-10 결과 — IN_PROGRESS

## local-release-001/002 — 로컬 HTTP·합성 CI 영수증·안전 롤백 (2026-11-30 KST)

- [원시 결과 001](evidence/local-release-001/result.json): 최초 **14/15 PASS, 1/15 FAIL**. 오래된 안전 세대 롤백에서 실제로는 **차단 URL 재노출을 먼저 거부**했지만 테스트가 안전 세대 후퇴 오류만 기대해 결과 판정 1건이 실패했다. 게이트의 차단 자체는 성공했으며 기대 오류를 정확히 바꿔 재검증했다.
- [최종 원시 결과 002](evidence/local-release-002/result.json): **15/15 PASS**. 일회용 HTTP 127.0.0.1에서 합성 /·/catalog.json 200, 직접 과거 스냅샷 경로 404, 최신 안전 sequence/차단 URL 갱신 후 503, 새 안전 후보 재배포 후 200, 과거 복원/CI 실패·잘못된 SHA/비호환 DB schema 배포 거부, 운영 점검 모의 503 및 안전 복귀 확인. 실행 종료 후 임시 아티팩트/리스너 정리. **클라우드 공개·실제 배포는 실행하지 않았다.**
- [합성 배포 게이트 단위](tests/test_release_gate.py): CI 필수 검사 성공/실패/누락, 정확한 tested SHA/산출물 SHA, 불변 스냅샷 변조, 차단 URL/HTML·카탈로그 불일치, 안전 세대·스키마 롤백, 손상 활성 포인터·보수적 재초기화 **36 PASS**. [CI 후보 생성 회귀](tests/test_ci_candidate.py) 3 PASS, [workflow 정책 회귀](tests/test_ci_workflow_policy.py) 3 PASS. SP-10 관련 **42 PASS**.
- [로컬 결과 요약](evidence/local-release-002/summary.md): SP-03/04/09/10 전체 **223 PASS / 1 SKIP**(기존 Windows symlink 권한 제한). 컨테이너·실서비스 리소스는 변경하지 않았다.
- [로컬 CI 후보](evidence/local-ci-candidate-001/candidate.json): 실제 로컬 Git HEAD에 결속한 합성 아티팩트를 생성했다. 영수증 및 GitHub 서버측의 해당 커밋 테스트 결과를 증명하지 않으며 공개를 승인하지 않는다.
- [실제 GitHub Actions 실행 #46432904950](evidence/github-actions-001/summary.md): **run completed/success**, SHA bdcdb03, 필수 테스트·합성 후보 작업 둘 다 성공. GitHub Ubuntu 단위 **222 PASS/2 SKIP**, 로컬 HTTP 리허설 **15/15 PASS**. 합성 candidate 아티팩트를 실제 내려받아 commit·파일 바이트/manifest SHA-256이 CI 작업 로그와 일치함을 확인했다. **실제 서비스 배포는 하지 않았다.**

## 게이트

- **PARTIAL PASS:** P0 합성 10-A는 실제 GitHub CI 필수 테스트와 정확한 HEAD/합성 산출물 SHA 결속까지 확인, 10-C는 로컬 릴리스·롤백 안전성 및 일회용 HTTP smoke만 통과.
- **NOT_RUN:** 운영 배포 시스템이 GitHub 성공 run을 강제하는 경로·branch protection, 실제 Cloudflare/AWS 배포·DB migration·rollback, Django 설정/HTTPS/비밀·Dependabot, 외부 모니터/Discord 경보/중복 제한, 실제 제품 E2E.
- **BLOCKED:** SP-09 오프호스트 데이터 복구·실제 안전 원장 분리는 미완료; 해당 항목을 우회해 공개할 수 없다. 최종 P1 공개 게이트는 계속 보류한다.
