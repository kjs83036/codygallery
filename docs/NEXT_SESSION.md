# 다음 세션 인계 — 코디갤러리
- 기준: 2026-12-01 KST. 시작 시 `AGENTS.md`, `git status --short --branch`, `git rev-parse HEAD`, 최근 커밋을 확인한다.
- 마지막으로 확인한 배포 기준 원격 `main` 커밋: **`e3ea6a79500e2df368eee774037bae450921ff73`**. [push CI #46464784447](https://github.com/kjs83036/codygallery/actions/runs/46464784447) 필수 두 작업 PASS, 승인형 Cloudflare [배포 #46464992801](https://github.com/kjs83036/codygallery/actions/runs/46464992801) 완료. **문서 병합 뒤 HEAD는 달라질 수 있으므로 시작 때 직접 조회**한다.
- 마지막 확인 저장소 `main`: PR #18 병합 **`b8ccdb951c767b5ad664d1d5191a595dc35caf45`**(실제 `git rev-parse HEAD` 확인 필수). `e3ea6a7`은 **마지막 Cloudflare 배포 기준**. 공급자 단일 GET #46559396901 및 이중 GET #46563158296은 승인 후 실행, 과거 `aliases:null`로 안전 차단(exit 2).
- 목표: `G-002/T-002~004`, `G-003/T-005` IN_PROGRESS, `T-001` DONE, `T-006` PLANNED. D-003 ACCEPTED, D-004~D-009 PROPOSED.

## 확인된 증거
- [SP-10 최신 승인형 Pages](../spikes/sp-10/evidence/pages-ci-deploy-001/summary.md): GitHub Environment 승인 완료, `main` `e3ea6a7` CI→전용 Pages production 실제 배포 **PASS**. canonical·신규 고유 주소 `23f0d23b`의 두 파일 **20/20 바이트 일치**; 구 고유 URL 두 곳도 **18/18 접근 지속**. 구 버전 대기 #46462087236 취소, 실제 #46464992801 성공. [2026-12-01 읽기 전용 제거 게이트](../spikes/sp-10/evidence/history-removal-002/summary.md)는 canonical **6/6 PASS**, 구 주소 **12/12 여전히 200**, 제거 **FAIL**; SP-10 80·SP-04 28 테스트 PASS. 기존 안전 제거·provider 우회 문제는 별도 미완료.
- [SP-04/SP-10 공급자 안전 게이트 002](../spikes/sp-10/evidence/provider-preflight-002/summary.md): GitHub Environment 사용자 승인 후 Cloudflare REST GET 성공. 활성 `canonical_deployment`=`latest_deployment`=`23f0d23b` 및 전체 production 3개 UUID·소스/호스트 **PASS**. 과거 두 배포 `aliases:null` → 별칭 부재 미확정 **BLOCKED**, 로컬 null 회귀 추가. 원격 canonical **6/6 PASS**, 과거 URL **12/12 HTTP 200**으로 제거 **FAIL**. 실제 삭제·purge·롤백 NOT_RUN.
- [SP-04/SP-10 게이트 003](../spikes/sp-10/evidence/provider-preflight-003/summary.md): Edge 공급자 대시보드에서 Production 배포 3개·분기 `main`, 사용자 설정 도메인 미등록을 확인. 별도 preview/branch alias 부재는 **미확정/BLOCKED**. 공급자 신원을 연속 두 번 읽어 배포/별칭/도메인 변경 시 차단하는 코드·회귀 **144 PASS**. 원격 canonical **6/6 PASS**, 과거 고유 URL **12/12 200**, 제거 FAIL 유지. 실제 삭제·purge·캐시 전파·복귀 NOT_RUN.
- [원격 이중 GET 승인 후 실증 004](../spikes/sp-10/evidence/provider-preflight-004/summary.md): [실행 #46563158296](https://github.com/kjs83036/codygallery/actions/runs/46563158296), 보호 `main` `87627e6`, Environment 사용자 승인 후 실제 **두 GET 실행**. 공급자 현재 production ID 및 목록·과거 배포 동일 **PASS**, `provider_state_stable=true`; 과거 `aliases:null` → **BLOCKED**. 해당 run `completed/failure`는 의도한 안전 exit 2다. 관련 로컬 **145 PASS**, 삭제·배포 NOT_RUN.
- [SP-04/SP-10 별칭 범위 독립 CLI](../spikes/sp-10/evidence/alias-scope-001/summary.md): Wrangler 인증 후 Preview **0건**, 기존 Production **3건**, 사용자 지정 도메인 **0건**, `PASS_SCOPE_ONLY`. 기존 `aliases:null` 의미는 미확정이며 삭제 사전 게이트 **BLOCKED**. 실제 배포 변경/삭제·purge NOT_RUN.
- [D-009 결정 일관성](DECISIONS.md): 최근 사용자 합의를 `ACTIVE_POLICY:D-009` 현재 유효 정책으로 명시, 관리자 직접 쓰기 `ACCEPTED_RISK`와 실험 `FAIL`, 강제 차단 `NOT_REQUIRED` 구분. SP-10 필수 CI에 `test_decision_consistency.py`를 직접 실행해 오래된 필수 조건·다음 우선순위 재유입을 차단한다. 과거 증거와 SP-04 삭제 안전 게이트는 보존.
- [SP-10 외부 감지](../spikes/sp-10/evidence/ops-monitor-003/summary.md): 전용 canonical 200/정확 바이트와 unavailable deployment 404를 구분하고 네 합성 사건의 첫 알림·중복 억제·delivery 실패 재시도·복구 후 재발 **13/13 PASS**. 실제 전체 앱 OFF와 Discord 실전 전달은 NOT_RUN.
- [SP-10 provider 우회](../spikes/sp-10/evidence/provider-bypass-001/summary.md): 기술적 **FAIL**. `main` required checks가 있어도 계정 소유자의 Wrangler Pages Write로 직접 production 배포 가능하다. [D-009 현재 유효 결정](DECISIONS.md): 사용자 개인 관리 계정 관리자 예외는 `ACCEPTED_RISK`, 강제 차단은 `NOT_REQUIRED`. 정상 CI·승인형 배포는 필수이며 우회 실험 자체를 PASS로 바꾸지 않는다.
- [SP-10 GitHub 경계](../spikes/sp-10/CI_PAGES_ACCESS.md): 보호 `main` 두 필수 CI·strict·관리자 보호·승인형 Environment Secret 적용 PASS, 계정 수준 사람/로컬 Pages Write 우회 **FAIL 유지**. [DB readiness](../spikes/sp-10/evidence/django-host-ready-001/summary.md)의 최초 main CI #46463830094 **FAIL**은 보존, 후속 #46464784447에서 호스트 연결 2회·ORM migration **18/18 PASS**, 로컬 통합 **262 PASS/1 SKIP**.
- [SP-08](../spikes/sp-08/RESULT.md): 합성 이미지 12/12·Python 3.12/Pillow 12.3 12/12·Edge 14/14 PASS, PR #2로 필수 CI와 `main`에 반영. 실제 업로드·스토리지/CDN·제품 접근성은 NOT_RUN. Dependabot 자동 PR 생성은 확인했고 개별 주요 버전 호환 검토는 남음.
- [SP-10 로컬 Django 전체 OFF](../spikes/sp-10/evidence/local-app-off-002/summary.md): 임시 로컬 합성 Django 프로세스의 실제 종료→연결 오류→재기동 200→재종료와 알림 중복/재발 **2회 각 10/10 PASS**. GitHub run #46449317565의 Ubuntu 단계도 success이고 다운로드한 증거에서 10/10 및 기존 릴리스 15/15 PASS 재확인. 클라우드 실제 전체 OFF, 독립 감지와 Discord 전달은 여전히 NOT_RUN.
- [SP-09](../spikes/sp-09/RESULT.md): 합성 PG17 청크 AES-256-GCM 복원 2회 각 13/13, 재래핑 19/19, 역할 분리 8/8, AEAD 14/14, checkpoint/경계/예약 복원 29/29. 외부 독립 저장소·영구 키/anchor·물리 장치 복원·자동화는 미완료, 원격 전송 BLOCKED_TOOL_SAFETY.
- [SP-07](../spikes/sp-07/RESULT.md): 실제 HTTPS redirect/사설 DNS 목적지 12/12, 제어 DNS rebind·취소 26/26, 로컬 IPv4/IPv6·합성 DB 26/26, AWS 안전 redirect 28/28 부분 PASS. AWS 동일 시간/본문/동시성 제한은 도구 통제로 BLOCKED.
- [SP-04](../spikes/sp-04/RESULT.md): 전용 Pages V1/V2·이전 deployment/preview 제거·강화·Edge 실측 PASS. 과거 고유 URL 지속 접근 위험과 초기 TLS 실패 보존; 타 PoP·정확한 제거 시간·원격 경합은 미완료.
- [SP-05](../spikes/sp-05/RESULT.md): 합성 Django 15/15, 로컬 TLS/Edge OAuth state·Origin/CSRF·세션 18/18. 실제 Discord 앱/가입/탈퇴/콜백은 NOT_RUN.
- [SP-01](../spikes/sp-01/RESULT.md): Pages 240/240, AWS SSH 터널 90/90, Funnel HTTPS 9/9. Render 자연 cold p95 12.704초로 01-C 10초 기준 FAIL 유지. Django 운영형 합성 보안 설정은 SP-10 CI에서 검사한다.
- AWS 서울 EC2 1대·암호화 gp3는 유지. Free Plan 만료 2027-02-25 19:22 KST, 로컬 이전 목표 2027-02-11 이전. 월말 확정 비용·정식 운영 HTTPS/인증·DB 전체 장애는 미완료.

## 다음 3개 행동
1. **SP-10 다음 우선순위 — 안전 롤백·운영 감지:** [D-009](DECISIONS.md)에서 관리자 직접 Pages Write 우회는 `ACCEPTED_RISK`, 기술적 강제 차단은 `NOT_REQUIRED`(재상정 금지). SP-10 10-C 안전 원장·차단 URL·DB 호환 롤백의 격리 통합 검증과 10-D 클라우드 전체 앱 OFF/독립 감지를 우선한다. SP-04의 과거 `aliases:null`은 `BLOCKED`; 기존 증거용 Pages 삭제 금지, 별도 안전 원장·발행 정지/복귀·`t0`·타 PoP 검증이 필요하다.
2. **SP-09·SP-07:** 독립 오프호스트 백업은 `BLOCKED_TOOL_SAFETY`를 우회하지 않는다. SP-07 AWS 동일 시간·용량·동시성 및 공인 DNS·타 VPC/metadata 격리의 실제 경계 검증 재개 조건 확인.
3. **SP-05/SP-10 10-D:** 사용자가 소유한 테스트 Discord 앱·채널/계정이 준비되면 실제 OAuth·가입·알림 전달 및 격리된 클라우드 전체 앱 OFF를 검증한다. 사용자 최종 제품 E2E·P1 공개는 별도 승인이 필요하다.

## 차단·금지 경계
- 기존 Neon `codygallery`의 용도 미확정: 강제 장애·스키마/데이터 쓰기 금지. 학생 데이터·운영 Discord 토큰·개인 비밀·실제 제품 URL을 실험에 넣지 않는다.
- 기존 `codygallery-sp01`, `codygallery-sp04-20261130a`, 증거용 `codygallery-sp10-20261130a`와 현재 AWS EC2 1대는 보존. 프로젝트 삭제·중복 EC2·유료 자원·카드 등록·플랜 전환 금지.
- Tailscale Funnel/Serve 공개 설정은 둘 다 `{}`인 상태를 유지. Chrome CoS 탭 보호, 일반 브라우징·콘솔은 Edge 사용.
- 실제 서비스 공개·운영 DB 이전·P1 승인은 SP-04/05/07/09/10과 기획 정책 게이트 전 BLOCKED. 상태 기준은 `PROJECT_MAP.md`, `DECISIONS.md`, 각 `spikes/sp-*/RESULT.md`다.
