# 다음 세션 인계 — 코디갤러리
- 기준일: 2026-11-30 KST; 새 세션은 `AGENTS.md` 순서로 현재 파일·Git 상태를 재확인한다.
- 브랜치 스냅샷: `feat/sp-01-cloud-spike` (원격 추적 `origin/feat/sp-01-cloud-spike`).
- 마지막 실험 기록 기준 HEAD: `bd988fc9b963a45101982ef7e827c85dd4b728d6` (cloud-014 기록; 이 문서 작성 전). 실제 최신 HEAD는 `git rev-parse HEAD`로 조회한다.
- 단계: P0 기술 검증 중. `T-001` P0-00 DONE, `T-002` SP-01 IN_PROGRESS, `T-003` SP-02~12 PLANNED.
- 최종 호스팅·정식 공개 승인: 미확정. SP-01 합성 클라우드 배포는 운영 제품이 아니다.

## 확인된 결과
- Cloudflare Pages `codygallery-sp01.pages.dev`: 실제 합성 공개 페이지 브라우저 240/240 및 링크 클릭 2/2, 2초 기준 8개 조건 PASS.
- Render Free `codygallery-sp01-api.onrender.com`: 활성 API 60/60, 강제 Suspend 중 Pages 링크 10/10 PASS.
- Render 자연 cold 정식 10/10: nearest-rank p95 12,703.63ms로 01-C 제안 10초 기준 **FAIL**; 제외 표본을 임의 포함하지 않는다.
- Neon Free 실제 scale-to-zero 복귀 5/5: HTTP p50 3,221.84ms, p95 3,258.74ms; 장기 SLA 판정은 아님.
- Cloudflare Pages 이전 고유 배포 URL은 직접 접근 가능함을 관찰했다. SP-04 긴급 제거의 검증 대상이다.

## 바로 다음 작업
- 1. SP-01 01-D: 실제 DB 불가 조건의 안전한 실험 가능 여부부터 확인한다. 기존 Neon 프로젝트 용도가 미확정이면 대상 변경을 보류하고 `BLOCKED`를 명시한다.
- 2. SP-01 01-A/01-E: 무료 플랜·계정 조건과 누락된 이미지/백업/예약 실행/격리/경보 비용 근거를 조사하고, 확정할 수 없는 수치는 전제로 남긴다.
- 3. SP-01 잔여 판정 후 `T-002`를 갱신하고 SP-02/03/04/05/06/07/09 및 P0의 SP-08/10 선행 검증을 이어간다. 실패한 01-C를 임의 PASS로 바꾸지 않는다.

## 차단 및 경계
- `BLOCKED` 후보: 기존 Neon `codygallery`가 전용 실험 DB인지 확인되지 않아 강제 DB 장애를 미실행. 격리된 실험 자원·권한을 확인하면 재평가한다.
- `NOT_RUN`: 실제 Discord 인증 실패(SP-05), 긴급 제거·과거 URL 차단(SP-04), 실운영 외부 URL 격리(SP-07), 01-E 일부 한도·안전 비용 실증.
- 카드 등록·유료 전환·자동 과금 위험 작업 금지; Koyeb 제외(D-002). 운영 서비스 공개, 기존 배포·DB 삭제 또는 장애 유발 금지.
- 비밀값·학생 정보·계정 식별자·실제 DB URL을 문서와 Git에 기록하지 않는다. 브라우저 일반 조사에는 Edge를 이용한다.

## 근거와 인계 갱신
- 목표: `docs/PROJECT_MAP.md`; 결정: `docs/DECISIONS.md`; 기준: `docs/TECHNICAL_VALIDATION.md`, `docs/P0_EXECUTION_PLAN.md`.
- 정책/배포 경계: `spikes/sp-01/POLICIES.md`, `spikes/sp-01/DEPLOYMENT_GATE.md`.
- 원본 결과: `spikes/sp-01/RESULT.md`; 최신 증거: `spikes/sp-01/evidence/cloud-013/summary.md`, `spikes/sp-01/evidence/cloud-014/summary.md`.
- 새 증거가 생기면 RESULT와 관련 지도/결정을 갱신한 뒤 이 파일의 완료·차단·다음 행동만 수정한다.
