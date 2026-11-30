# SP-03 결과 — 진행 중

## local-publish-001 (2026-11-30 KST)

- 로컬 합성 [`test-results.xml`](evidence/local-publish-001/test-results.xml) **13/13 PASS**. 최초 미발행 점검 상태, 발행 뒤 실제 로컬 HTTP HTML·JSON 검증, 발행 전 오류 시 이전본 유지, 오래된 발행 재시도 거부, 동시 20 버전 단조 활성화, 비공개 필드·HTML 이스케이프, 스냅샷 무결성 오류 및 활성 manifest 변조 시 점검 상태를 확인했다. `bool`·실수·문자열·0·음수 버전을 거부하며 복구 불능 활성 manifest를 만들지 않는 경계 6개를 추가했다.
- 활성 포인터는 로컬 원자적 파일 교체와 단일 프로세스 락으로 제어했다. **03-A/B/C/E 일부 PASS**, CDN 실배포·다중 worker 경쟁·DB/outbox 통합·발행 p95/최대 시간·30회 표본은 NOT_RUN.
- SP-03 전체 **IN_PROGRESS**. 프로세스별 Lock이므로 별도 발행 인스턴스 간 세대 전진은 보장하지 않으며, 실제 CAS/직렬 실행 게이트가 필요하다. 이 시험은 과거 공개 artifact·브라우저/서비스 캐시 제거를 보증하지 않는다. [SP-04](../sp-04/RESULT.md)에서 로컬 안전 게이트를 검증했다.

## 후속

02-A outbox 연동으로 발행 재시도·중복 소비·낡은 세대 승격을 제한한 뒤, 폐기 가능한 테스트 Cloudflare Pages 프로젝트에서 정확한 공개 manifest/캐시·이전 고유 URL을 검증한다. 최종 완료 표시는 실제 공개 URL 검증 이후로 제한해야 한다.
