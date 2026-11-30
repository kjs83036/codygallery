# SP-10 Cloudflare Pages 실제 격리 배포·롤백 001

- 실행일: 2026-11-30 KST
- 범위: 신규 격리 프로젝트 `codygallery-sp10-20261130a`만 사용. 기존 `codygallery-sp01`, `codygallery-sp04-20261130a`는 변경하지 않았다.
- 배포 입력: [GitHub Actions 002](../github-actions-002/summary.md)에서 success가 확인된 HEAD `d01a4aaa72f60f4726dc1fb2afc6ca21c833abc2`의 합성 후보. 공개한 파일은 `index.html`, `catalog.json` 두 개뿐이다.
- manifest artifact SHA-256: `5fbfaf91d057b480da2acf715b09f5321fc34674d1f5351a69b854ace8621a4a`.
- 첫 production deployment: `1c5eac80-3868-4dfa-8230-8e7b15e014c5`, source `d01a4aa`.
- 두 번째 production deployment: `8c70d695-6724-4ae6-acfe-06948f9037e5`, source `d01a4aa`. 같은 검증 후보라 Cloudflare 업로드는 기존 두 asset을 재사용했다.

## 원격 검증과 실제 rollback

- 첫 원격 probe는 canonical의 두 파일이 각 5/5, 합계 **10/10 PASS**였지만 두 고유 deployment URL은 TLS `SSLError`로 **20/20 FAIL**했다. DNS A/AAAA는 정상 해석됐고 즉시 재시도도 같은 결과였다. 초기 인증서 준비 지연의 원시 실패로 보존한다: [첫 결과](before-rollback/summary.json), [재시도](before-rollback-retry/summary.json).
- Cloudflare 대시보드에서 현재 production이 두 번째 deployment인 상태를 확인하고, 첫 번째 deployment의 `이 배포로 롤백`을 실행했다. 대시보드가 `1c5eac80...`로 production rollback 완료를 명시했고 현재 Production 카드도 첫 deployment로 변경됐다.
- rollback 뒤 canonical + 첫 번째 고유 URL + 두 번째 고유 URL의 `index.html`/`catalog.json`을 각 5회씩 재조회했다. **30/30 HTTP 200 및 기대 바이트와 SHA-256 일치 PASS**: [사후 결과](after-rollback/summary.json).
- [rollback 전 목록](deployments-before-rollback.json)과 [rollback 후 목록](deployments-after-rollback.json)은 두 immutable deployment가 모두 남아 있음을 보여준다. production 포인터만 첫 번째로 되돌아갔다.

## 판정과 한계

- **PASS:** 검증된 동일 합성 후보를 실제 Cloudflare Pages production에 두 번 배포하고, 공급자 UI의 실제 rollback으로 이전 성공 deployment를 production에 복원한 뒤 원격 바이트를 검증했다.
- **위험 보존:** rollback 후에도 최신 두 고유 deployment URL은 모두 직접 접근 가능했다. provider rollback은 과거/다른 고유 URL 제거 기능이 아니므로 SP-04의 제거·차단 게이트를 대체하지 않는다.
- 두 deployment가 모두 같은 최신 안전 후보이므로, 이 실험은 provider rollback 동작과 바이트 보존을 증명하지만 **오래된 안전 sequence·차단 URL·비호환 schema를 가진 실제 provider deployment의 rollback 거부**를 증명하지 않는다. 그런 후보는 로컬 release gate에서 차단되지만 Pages Write 권한 보유자가 대시보드/API를 직접 사용하면 게이트를 우회할 수 있다.
- 실제 제품 DB schema migration/rollback, AWS 배포 rollback, 외부 안전 원장, 운영 모니터·Discord 알림은 **NOT_RUN**이다.
- 격리 프로젝트는 증거 보존을 위해 삭제하지 않았다. 카드 등록·유료 플랜·기존 운영 리소스 변경은 없었다.
