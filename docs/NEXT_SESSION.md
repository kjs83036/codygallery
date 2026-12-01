# 다음 세션 인계 — 코디갤러리
- 기준: 2026-12-01 KST. `git status --short --branch`, `git rev-parse HEAD`, 최근 커밋 및 각 `RESULT.md`의 원시 증거에서 현재 상태를 확인한다.
- 마지막 검증한 `main` HEAD `3c0a2f4594d4dcf69e8eee194922b8ffeadbec66` (PR #26 병합, 증거 PR 후 변경 가능). [main CI #46589303296](https://github.com/kjs83036/codygallery/actions/runs/46589303296) 필수 두 작업 성공. 기존 SP-10 승인형 Pages 배포 기준 HEAD `e3ea6a7`, [배포 #46464992801](https://github.com/kjs83036/codygallery/actions/runs/46464992801).
- 목표: `G-002/T-002~004`, `G-003/T-005` IN_PROGRESS; `T-001` DONE, `T-006` PLANNED. D-003 ACCEPTED, D-004~D-009 PROPOSED. [목표 지도](PROJECT_MAP.md) · [결정 기록](DECISIONS.md).

## 최근 확인된 SP 증거
- [SP-04 다른 네트워크 실제 재검증](../spikes/sp-04/evidence/cdn-other-vantage-002/summary.md): 수정 후 GitHub [#46578814402](https://github.com/kjs83036/codygallery/actions/runs/46578814402) **SEA 60/60 PASS**(기본·최신 V2 40/40 정확 바이트, 구 V1 20/20 404). 첫 [MSP #46578011749](../spikes/sp-04/evidence/cdn-other-vantage-001/summary.md) **20/60 FAIL**은 Windows 업로드 CRLF/Ubuntu 체크아웃 LF 기대값 차이로 확인·원본 보존, 원시 SHA 오프라인 재분석 60/60은 별도. 전역 PoP/HIT-MISS 미증명.
- [SP-04 신규 무료 Worker/SQLite DO 공개 안전 게이트](../spikes/sp-04/gate-worker/evidence/summary.md): 기존 Pages 보존. 안전 V1→차단·복구 **6/6 PASS**, 차단 `t_verified-t0=11.906초`(단일 관측 경로), 이후 독립 [GitHub DFW 20/20](../spikes/sp-04/gate-worker/evidence/github-remote-001/summary.md) PASS. 새 [정적 안전 shell + 매개 API](../spikes/sp-04/gate-worker/evidence/mediated-live-002/summary.md)를 **같은 Worker origin**에 적용. 첫 전파 001 **28/30 FAIL** 보존, 이후 LAX **30/30 PASS**(정적 20, 빈 V2 카탈로그 5, 구 이미지 404 5). 기존 Pages 삭제 **80.469초/60초 FAIL**, `aliases:null` **BLOCKED** 유지.
- [SP-10 10-D 외부 독립 실행기](../spikes/sp-10/evidence/ops-external-durable-002/summary.md): 기존 Pages HTTPS 11회·독립 프로세스 8개·SQLite 합성 장애/복구 12/12 PASS. 후속 [GitHub Ubuntu #46585884442](../spikes/sp-10/evidence/ops-github-runner-remote-001/summary.md) 실제 HTTPS **3/3**, 별도 Python 프로세스 2개, 검사 **5/5 PASS**·감사 0건(정상). 실제 전체 클라우드 OFF/Discord/상시 독립 스케줄러 NOT_RUN.
- [SP-09 신뢰 하한 실패 도메인](../spikes/sp-09/evidence/trust-domain-001/summary.md): 분리 floor **8 PASS / 공동 rollback 1 GAP_CONFIRMED**. 후속 [단조 floor API 계약](../spikes/sp-09/evidence/monotonic-floor-002/summary.md) 로컬 CAS·부분 게시 fail-closed **9/9 PASS**, 동시 writer 8명 중 1명 승자. 실제 독립 저장소·키 미실증, `BLOCKED_TOOL_SAFETY` 유지.
- [SP-10 10-C 서명 원장·DB·HTTP 통합](../spikes/sp-10/evidence/signed-rollback-local-003/summary.md): SP-09 서명 checkpoint와 SP-10 공개 게이트, 일회용 network-none PG17 schema `2→3→2` 연동. 차단 URL 재노출·원장 후퇴·비호환 rollback 503/거부, 안전 복구 200 **26/26 PASS**, 신규 단위 7/7 PASS. 이전 002 초기 DB 준비 실패 기록 보존. 운영 키·DB·CDN 미실증.
- [SP-10 10-D 영속 알림 원장](../spikes/sp-10/evidence/ops-monitor-durable-005/summary.md): 메모리 원장의 발송 전 중복 위험을 보완. SQLite 트랜잭션/임대/만료 ACK 거부·감사, 독립 Python 프로세스 **11회·10/10 PASS**, 감사 13건; 동시 실행기 8개 중 한 개만 선점. 실제 Discord/클라우드 전체 OFF/독립 스케줄러 NOT_RUN.
- 관련 로컬 회귀: SP-03/04/08/09/10 및 게이트 Python **384 PASS, 1 SKIP, 27 subtests PASS**, Worker·safe-shell Node **19 PASS**. [main CI #46589303296](https://github.com/kjs83036/codygallery/actions/runs/46589303296) SUCCESS, D-009 정합성 테스트 포함. 상세는 [SP-04 RESULT](../spikes/sp-04/RESULT.md)와 [SP-10 RESULT](../spikes/sp-10/RESULT.md).
- [Pages 승인형 배포](../spikes/sp-10/evidence/pages-ci-deploy-001/summary.md): 보호 `main`·필수 CI·Environment 승인 후 합성 Pages production **20/20** 정확 바이트. 이전 고유 URL **18/18 접근 지속**. [읽기 전용 제거 게이트](../spikes/sp-10/evidence/history-removal-002/summary.md)는 canonical **6/6 PASS**, 과거 URL **12/12 200**으로 제거 **FAIL**.
- [Cloudflare 공급자 이중 GET](../spikes/sp-10/evidence/provider-preflight-004/summary.md): 승인형 실행 #46563158296에서 활성 ID/3개 production 상태 두 번 일치 PASS, 과거 배포 `aliases:null` 의미 **BLOCKED**. [Wrangler 별칭 범위 확인](../spikes/sp-10/evidence/alias-scope-001/summary.md)은 preview 0/사용자 지정 도메인 0으로 `PASS_SCOPE_ONLY`; 실제 삭제·purge·타 PoP NOT_RUN.
- [D-009 현재 효력](DECISIONS.md): 정상 배포 `REQUIRED_CI_AND_APPROVAL`, 관리자 Pages Write는 사용자 `ACCEPTED_RISK`, 기술적 강제 차단 `NOT_REQUIRED`. [직접 우회 실험](../spikes/sp-10/evidence/provider-bypass-001/summary.md)은 기술적 `FAIL`로 유지하며 새 증거나 운영 경계 변경 없이 재상정하지 않는다. 안전 원장·원격 과거 URL·제품 DB·운영 알림은 별도 미완료.
- [SP-09](../spikes/sp-09/RESULT.md): 합성 청크 AEAD/PG17 복원·서명 checkpoint·키 재래핑·역할 분리 부분 PASS. 독립 오프호스트 보존/영구 키·신뢰 anchor·운영 자동화 미완료, 원격 전송 `BLOCKED_TOOL_SAFETY`.
- [SP-07](../spikes/sp-07/RESULT.md): 로컬/격리 DNS·redirect·취소·AWS 일부 PASS, 실제 AWS 10초/1MiB/동시성 제한 BLOCKED.
- [SP-05](../spikes/sp-05/RESULT.md): 로컬 OAuth/Origin/CSRF/세션 fixture PASS, 실제 Discord 가입·탈퇴·callback NOT_RUN. [SP-04](../spikes/sp-04/RESULT.md): 전용 Pages V1/V2·원격 제거 일부 PASS, 과거 고유 URL 접근 위험 유지.
- [SP-01](../spikes/sp-01/RESULT.md): Pages 240/240·AWS SSH 90/90·Funnel HTTPS 9/9 PASS. Render 자연 cold 01-C p95 12.704초로 10초 기준 FAIL 유지. AWS 서울 EC2 1대 유지, Free Plan 만료 2027-02-25 19:22 KST, 로컬 이전 목표 2027-02-11 이전.

## 다음 3개 행동
1. **SP-10 다음 우선순위 — 10-C 안전 롤백 → 10-D 감지·알림:** 새 정적 shell은 데이터 없이 Worker 정적 Assets 4개만 유지하고 동적 카탈로그·이미지는 DO 게이트를 통과한다. [별도 GitHub 원격 읽기 워크플로](../.github/workflows/sp04-do-gate-readonly.yml)에서 신규 6경로를 재검증하고, 오래된 Pages URL·이미지 직접 접근이 남지 않는 제품 구조를 설계한다. 서로 다른 PoP에서 **차단 개시부터 실시간 60초 내 전파**는 NOT_RUN, 정적 Pages 기존 **80.469초/60초 FAIL** 유지, SP-10 `aliases:null` 삭제 금지.
2. **SP-10 10-D:** 별도 Ubuntu HTTPS 3/3·2프로세스 정상 감지는 PASS. 남은 것은 실제 격리 클라우드 앱 전체 OFF·복구, 독립 상시 스케줄러, Discord 테스트 채널 실제 전달/수신/재시작/중복. 모의 ACK를 실제 발송으로 쓰지 않는다.
3. **SP-09/SP-07/SP-05:** 단조 floor 외부 저장소·영구 키·실제 다중 writer/백업 공동 장애 검증 전에는 P1 공개 금지. 오프호스트 `BLOCKED_TOOL_SAFETY` 우회 금지; AWS URL 제한 및 실제 Discord OAuth 테스트 사용자 준비 후 재개.

## 차단·금지 경계
- 기존 Neon `codygallery` 소유·실험 전용 여부 미확정: 임의 DB 강제 장애·스키마/데이터 변경·쓰기 금지. 학생 데이터·운영 인증/비밀값을 합성 실험에 사용하지 않는다.
- 기존 Cloudflare `codygallery-sp01`, `codygallery-sp04-20261130a`, `codygallery-sp10-20261130a` 및 AWS EC2 1대 보존. 이번에 만든 무료 합성 Pages `codygallery-sp04-1201safe`는 안전 V2만, 신규 무료 Worker `cg-sp04-do-gate-1201`는 DO **세대 5·안전 V2**만 유지. 실험 종료 전 증거 자원 정리 금지; 유료 전환·카드 등록·실서비스 DB/이미지·기존 증거 배포 쓰기 금지.
- Tailscale Funnel/Serve `{}` 유지. Chrome CoS 대화 탭 보호, 일반 조회·관리 화면은 Edge 사용. 사용자 최종 제품 E2E·P1 공개·운영 DB 이전·실제 AWS 종료는 별도 게이트 및 승인 전 `BLOCKED`.
