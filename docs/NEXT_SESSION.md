# 다음 세션 인계 — 코디갤러리
- 기준일: 2026-11-30 KST; 새 세션은 `AGENTS.md` 순서로 현재 파일·Git 상태를 재확인한다.
- 브랜치 스냅샷: `feat/sp-01-cloud-spike` (원격 추적 `origin/feat/sp-01-cloud-spike`).
- 마지막 AWS 사전 검증 착수 HEAD: `b80cde306299c83e32ea3ab3957024e387ddbd1e`. 실제 최신 HEAD는 `git rev-parse HEAD`로 조회.
- 단계: P0 진행 중. `T-001` DONE, `T-002` SP-01 IN_PROGRESS, `T-003` SP-02~12 PLANNED. D-003: `T-004` AWS 후보 IN_PROGRESS, `G-003/T-005~006` 로컬 이전 PLANNED.
- 최종 호스팅·정식 공개 승인: 미확정. 기존 합성 클라우드 배포는 운영 제품이 아니다.

## 확인된 결과
- Cloudflare Pages `codygallery-sp01.pages.dev`: 실제 합성 공개 페이지 브라우저 240/240 및 링크 클릭 2/2, 2초 기준 8개 조건 PASS.
- Render Free `codygallery-sp01-api.onrender.com`: 활성 API 60/60, 강제 Suspend 중 Pages 링크 10/10 PASS.
- Render 자연 cold 정식 10/10: nearest-rank p95 12,703.63ms로 01-C 제안 10초 기준 **FAIL**; 제외 표본을 임의 포함하지 않는다.
- Neon Free 실제 scale-to-zero 복귀 5/5: HTTP p50 3,221.84ms, p95 3,258.74ms; 장기 SLA 판정은 아님.
- Cloudflare Pages 이전 고유 배포 URL은 직접 접근 가능함을 관찰했다. SP-04 긴급 제거의 검증 대상이다.
- AWS 로그인 콘솔(2026-11-30): **6개월 Free Plan 89일 잔여**, 기존 비용 예산/이상 탐지 모니터 각 1개 활성, **서울 EC2 인스턴스 0개**. 크레딧 잔액·계정 번호는 Git에 기록하지 않는다. AWS 배포·응답속도 NOT_RUN.
- [aws-preflight-001](../spikes/sp-01/evidence/aws-preflight-001/summary.md): 글로벌 EC2 컴퓨팅/스토리지 0, 서울 `t3.micro` 적격·Linux $0.013/h, 월 $1 예산 실제 비용 >$0.01 알림(수신/크레딧 경보 NOT_RUN). Django pytest 6/6, Docker 빌드·루프백 API 3종·정리 PASS.

## 바로 다음 작업
- 1. [AWS→로컬 이전 실행계획](AWS_TO_LOCAL_PLAN.md) T-004: EC2 신규 생성 비용/보안·권한 게이트와 크레딧 경보 실효성 확인 후 합성 Django 이미지 배포 및 01-F 실제 AWS 성능 실측. **EC2 생성 BLOCKED, AWS API 시험 NOT_RUN**.
- 2. SP-01 01-D: 실제 DB 불가 조건의 안전한 실험 가능 여부 확인. 기존 Neon의 실험 전용 여부가 불명확하면 변경을 보류하고 BLOCKED 명시.
- 3. SP-01 01-A/01-E 비용 누락 근거 보강과 T-005 로컬 장비·공개 HTTPS/DNS·Docker/DB 이전 방식 조사. 이어 SP-02~10 필수 검증을 진행. Render 01-C FAIL 보존.

## 차단 및 경계
- `BLOCKED` 후보: 기존 Neon `codygallery`가 전용 실험 DB인지 확인되지 않아 강제 DB 장애를 미실행. 격리된 실험 자원·권한을 확인하면 재평가한다.
- `NOT_RUN`: AWS API 성능·로컬 이전, 실제 Discord 인증(SP-05), 긴급 제거·과거 URL 차단(SP-04), URL 격리(SP-07), 01-E 일부 비용.
- D-003: Cloudflare Pages 공개면 유지 → AWS EC2 임시 백엔드 후보 → 무료 플랜 만료 전(목표: 최소 14일 여유) 보유 로컬 컴퓨터로 이전. AWS 크레딧 만료일과 Free Plan 종료는 별개. EC2 유형·HTTPS 외부 접속/도메인 미정.
- 신규 AWS EC2/EBS/IPv4 생성은 크레딧 소모·권한 게이트로 BLOCKED. 카드 등록·유료 전환·무단 과금 위험 작업 금지; Koyeb 제외(D-002). 기존 배포·DB 삭제/장애 유발 금지.
- 비밀값·학생 정보·계정 식별자·실제 DB URL을 문서와 Git에 기록하지 않는다. 브라우저 일반 조사에는 Edge를 이용한다.

## 근거와 인계 갱신
- 목표: `docs/PROJECT_MAP.md`; 결정 D-003: `docs/DECISIONS.md`; 기준: `docs/TECHNICAL_VALIDATION.md`, `docs/P0_EXECUTION_PLAN.md`, `docs/AWS_TO_LOCAL_PLAN.md`.
- 정책/배포 경계: `spikes/sp-01/POLICIES.md`, `spikes/sp-01/DEPLOYMENT_GATE.md`. 원본 결과: `spikes/sp-01/RESULT.md`; 실측 `cloud-013`/ `cloud-014`; AWS `aws-preflight-001`.
- 새 증거가 생기면 RESULT와 관련 지도/결정을 갱신한 뒤 이 파일의 완료·차단·다음 행동만 수정한다.
