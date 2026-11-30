# 다음 세션 인계 — 코디갤러리
- 기준: 2026-12-01 KST. 시작 시 `AGENTS.md`, `git status --short --branch`, `git rev-parse HEAD`, 최근 커밋을 확인한다.
- 마지막으로 검증한 원격 `main` 근거: [PR #1](https://github.com/kjs83036/codygallery/pull/1) 병합 커밋 **cd589c2**, [push CI #46461847934](../spikes/sp-10/evidence/main-ci-deploy-001/summary.md) 두 필수 작업 PASS. 이후 작업 HEAD·원격 상태는 시작 때 반드시 조회한다. SP-08 신규 변경은 별도 후속 PR/CI 반영 상태를 확인한다.
- 목표: `G-002/T-002~004`, `G-003/T-005` IN_PROGRESS, `T-001` DONE, `T-006` PLANNED. D-003 ACCEPTED, D-004~D-009 PROPOSED.

## 확인된 증거
- [SP-10](../spikes/sp-10/RESULT.md): 보호된 `main` 병합 및 CI #46461847934 PASS, [승인형 배포 #46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236) preflight PASS·deploy 사용자 승인 대기. Django `check --deploy`, `merge_group`, tested HEAD·artifact 결속·이전 HTTP 리허설 15/15. SP-08 포함 로컬 **260 PASS/1 SKIP**, SP-01 9 PASS. `main`이 이후 바뀌면 기존 승인 대기 후보가 SHA 재검사에서 거부되므로 새 성공한 main CI run으로 다시 시작한다.
- [SP-10 Cloudflare](../spikes/sp-10/evidence/cloud-release-001/summary.md): 신규 `codygallery-sp10-20261130a`에 동일 안전 후보를 production 두 번 배포하고 두 번째→첫 번째 실제 rollback. 초기 고유 URL TLS 실패 20/20을 보존했고, rollback 후 canonical·두 고유 URL의 두 파일 반복 **30/30 바이트 일치 PASS**. 두 고유 URL은 계속 접근 가능하므로 SP-04 제거 게이트를 대체하지 않는다.
- [SP-10 외부 감지](../spikes/sp-10/evidence/ops-monitor-003/summary.md): 전용 canonical 200/정확 바이트와 unavailable deployment 404를 구분하고 네 합성 사건의 첫 알림·중복 억제·delivery 실패 재시도·복구 후 재발 **13/13 PASS**. 실제 전체 앱 OFF와 Discord 실전 전달은 NOT_RUN.
- [SP-10 provider 우회](../spikes/sp-10/evidence/provider-bypass-001/summary.md): **FAIL**. `main` required checks가 있어도 Wrangler Pages Write로 commit에 없는 로컬 바이트를 기존 `main` SHA Source로 production 배포 가능했고 최종 원격 **10/10**이 합성 payload와 일치했다. CI 전용 Pages Write 권한 경계가 필요하다.
- [SP-10 schema](../spikes/sp-10/evidence/schema-migration-002/summary.md): 일회용 PG17 v2→v3→v2 실제 migration/rollback, 실패 migration 원상복구, 데이터 digest 보존, schema v3 구버전 앱 rollback 차단 **13/13 PASS**. 001 FAIL 0/0도 보존.
- [SP-10 Django ORM](../spikes/sp-10/evidence/django-migration-003/summary.md): 격리 PG17에서 실제 Django migration 0001→0002→0001→0002, 데이터 보존·DDL 실패 원상복구·구버전 배포 차단과 loopback/영구 볼륨 부재 **17/17 PASS**. 최초 001 중단 및 002 16/16 기록 보존. GitHub run #46451296699에서도 두 job success, Ubuntu **246 PASS/2 SKIP**, 내려받은 원격 산출물의 migration **17/17 PASS/정리 PASS** 확인. 제품 모델 미구현이므로 제품 DB migration은 NOT_RUN.
- [main 보호 규칙](../spikes/sp-10/evidence/branch-protection-001/summary.md): 사용자 재인증 후 규칙 생성 완료. 일반 branch API에서 `protected=true`; `필수 합성 테스트`, `합성 후보 생성 (배포하지 않음)` 두 required GitHub Actions check가 `enforcement_level=everyone`으로 적용됨을 확인했다.
- [SP-10 CI 전용 Pages](../spikes/sp-10/CI_PAGES_ACCESS.md): GitHub Environment `sp10-pages-probe` 보호 브랜치/필수 승인 규칙과 Cloudflare 계정 `Pages Write` 토큰·Environment Secret 2개 확인. PR 리뷰 의무 **1→0**으로 조정 후 필수 CI/strict/관리자 보호 유지, PR #1 `main` 병합 완료. [승인형 사전 검증](../spikes/sp-10/evidence/main-ci-deploy-001/summary.md) PASS, Cloudflare 원격 배포/검증은 **BLOCKED_USER_APPROVAL/NOT_RUN**. 기존 관리자 provider 우회 FAIL 유지.
- [SP-08](../spikes/sp-08/RESULT.md): 합성 JPG/PNG/WebP 5,000,000바이트 경계, 해시 저장·재인코딩·이미지 삭제/복원 모형 12/12, Python 3.12/Pillow 12.3 단위 12/12, Edge 모바일/PC 14/14 및 압축 후보 12건 PASS. 실제 업로드·스토리지·CDN·제품 접근성은 NOT_RUN. SP-08을 새 CI의 필수 회귀에 연결하는 변경은 별도 Git 확인.
- [SP-10 DB readiness](../spikes/sp-10/evidence/django-host-ready-001/summary.md): PR #2 병합 `9b8d2f2` 직후 main CI #46463830094는 Django migration에서 `OperationalError` **FAIL**, 후보 생성 skipped; 내부 `pg_isready` 뒤 호스트 DB 인증 준비가 보장되지 않는 경계를 보완한 수정의 로컬 PG17 **18/18 PASS**, 통합 **262 PASS/1 SKIP**. 실제 main CI 재검증 완료 전 새 배포 승인형 워크플로 시작 금지.
- [SP-10 로컬 Django 전체 OFF](../spikes/sp-10/evidence/local-app-off-002/summary.md): 임시 로컬 합성 Django 프로세스의 실제 종료→연결 오류→재기동 200→재종료와 알림 중복/재발 **2회 각 10/10 PASS**. GitHub run #46449317565의 Ubuntu 단계도 success이고 다운로드한 증거에서 10/10 및 기존 릴리스 15/15 PASS 재확인. 클라우드 실제 전체 OFF, 독립 감지와 Discord 전달은 여전히 NOT_RUN.
- [SP-09](../spikes/sp-09/RESULT.md): 합성 PG17 청크 AES-256-GCM 복원 2회 각 13/13, 재래핑 19/19, 역할 분리 8/8, AEAD 14/14, checkpoint/경계/예약 복원 29/29. 외부 독립 저장소·영구 키/anchor·물리 장치 복원·자동화는 미완료, 원격 전송 BLOCKED_TOOL_SAFETY.
- [SP-07](../spikes/sp-07/RESULT.md): 실제 HTTPS redirect/사설 DNS 목적지 12/12, 제어 DNS rebind·취소 26/26, 로컬 IPv4/IPv6·합성 DB 26/26, AWS 안전 redirect 28/28 부분 PASS. AWS 동일 시간/본문/동시성 제한은 도구 통제로 BLOCKED.
- [SP-04](../spikes/sp-04/RESULT.md): 전용 Pages V1/V2·이전 deployment/preview 제거·강화·Edge 실측 PASS. 과거 고유 URL 지속 접근 위험과 초기 TLS 실패 보존; 타 PoP·정확한 제거 시간·원격 경합은 미완료.
- [SP-05](../spikes/sp-05/RESULT.md): 합성 Django 15/15, 로컬 TLS/Edge OAuth state·Origin/CSRF·세션 18/18. 실제 Discord 앱/가입/탈퇴/콜백은 NOT_RUN.
- [SP-01](../spikes/sp-01/RESULT.md): Pages 240/240, AWS SSH 터널 90/90, Funnel HTTPS 9/9. Render 자연 cold p95 12.704초로 01-C 10초 기준 FAIL 유지. Django 운영형 합성 보안 설정은 SP-10 CI에서 검사한다.
- AWS 서울 EC2 1대·암호화 gp3는 유지. Free Plan 만료 2027-02-25 19:22 KST, 로컬 이전 목표 2027-02-11 이전. 월말 확정 비용·정식 운영 HTTPS/인증·DB 전체 장애는 미완료.

## 다음 3개 행동
1. **SP-10:** 변경된 보호 `main`의 필수 CI 두 작업을 확인한다. 구 SHA의 대기 실행 [#46462087236](https://github.com/kjs83036/codygallery/actions/runs/46462087236)은 main 전진으로 취소 요청했다. 최신 main CI가 성공한 뒤에만 같은 HEAD의 새 승인형 Pages workflow_dispatch를 실행한다. 사용자는 `sp10-pages-probe` Environment 승인만 수행하고, 후속 원격 바이트·안전 경로 확인은 별도로 검증한다. 기존 provider 우회 FAIL 유지.
2. **SP-08/SP-10 CI 후속:** 합성 이미지·반응형 카드 코드를 새 PR과 필수 CI에 반영한 상태를 실제 GitHub에서 확인한다. 제품 이미지 업로드·저장소 삭제·모달/접근성·백업 통합은 P1 공개 게이트 전 별도 검증한다. Dependabot은 설정의 병합·동작을 별도 확인한다.
3. **SP-10 10-D 및 SP-09/07/05:** 소유 테스트 Discord 앱·채널이 준비되면 실제 알림·OAuth, 격리된 전체 앱 OFF를 검증한다. SP-09 독립 오프호스트 백업은 기존 BLOCKED를 유지하고 우회하지 않는다. SP-07 공인 DNS·타 VPC·metadata 경계를 후속 검증한다.

## 차단·금지 경계
- 기존 Neon `codygallery`의 용도 미확정: 강제 장애·스키마/데이터 쓰기 금지. 학생 데이터·운영 Discord 토큰·개인 비밀·실제 제품 URL을 실험에 넣지 않는다.
- 기존 `codygallery-sp01`, `codygallery-sp04-20261130a`, 증거용 `codygallery-sp10-20261130a`와 현재 AWS EC2 1대는 보존. 프로젝트 삭제·중복 EC2·유료 자원·카드 등록·플랜 전환 금지.
- Tailscale Funnel/Serve 공개 설정은 둘 다 `{}`인 상태를 유지. Chrome CoS 탭 보호, 일반 브라우징·콘솔은 Edge 사용.
- 실제 서비스 공개·운영 DB 이전·P1 승인은 SP-04/05/07/09/10과 기획 정책 게이트 전 BLOCKED. 상태 기준은 `PROJECT_MAP.md`, `DECISIONS.md`, 각 `spikes/sp-*/RESULT.md`다.
