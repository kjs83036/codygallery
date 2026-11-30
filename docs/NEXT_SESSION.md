# 다음 세션 인계 — 코디갤러리
- 기준일: 2026-11-30 KST; 새 세션은 `AGENTS.md` 순서로 현재 파일·Git 상태를 재확인한다.
- 브랜치 스냅샷: `feat/sp-01-cloud-spike` (원격 추적 `origin/feat/sp-01-cloud-spike`).
- 이번 T-005 실제 Funnel 정책 승인 전 시험 근거 커밋: `cbcb57f` (기기 연결·정책 승인 게이트). 실제 최신 HEAD는 `git rev-parse HEAD`로 조회한다.
- 단계: P0 진행 중. `T-001` DONE, `T-002` SP-01 및 `T-004` AWS 후보 IN_PROGRESS, `T-003` SP-02~12 PLANNED. D-003: `G-003/T-005` 합성 로컬 복원 리허설 착수로 IN_PROGRESS, `T-006` 실제 이전 PLANNED. D-004 고정 HTTPS 경로 PROPOSED.
- 최종 호스팅·정식 공개 승인: 미확정. 기존 합성 클라우드 배포는 운영 제품이 아니다.

## 확인된 결과
- Cloudflare Pages `codygallery-sp01.pages.dev`: 실제 합성 공개 페이지 브라우저 240/240 및 링크 클릭 2/2, 2초 기준 8개 조건 PASS.
- Render Free `codygallery-sp01-api.onrender.com`: 활성 API 60/60, 강제 Suspend 중 Pages 링크 10/10 PASS.
- Render 자연 cold 정식 10/10: nearest-rank p95 12,703.63ms로 01-C 제안 10초 기준 **FAIL**; 제외 표본을 임의 포함하지 않는다.
- Neon Free 실제 scale-to-zero 복귀 5/5: HTTP p50 3,221.84ms, p95 3,258.74ms; 장기 SLA 판정은 아님.
- Cloudflare Pages 이전 고유 배포 URL은 직접 접근 가능함을 관찰했다. SP-04 긴급 제거의 검증 대상이다.
- AWS 로그인 콘솔(배포 전): **6개월 Free Plan 89일 잔여**, 기존 비용 예산/이상 탐지 모니터 각 1개 활성. 이후 **서울 합성 EC2 1대 실제 생성**. 크레딧 잔액·계정 번호·공인 IP는 Git에 기록하지 않는다.
- [aws-preflight-001](../spikes/sp-01/evidence/aws-preflight-001/summary.md): 글로벌 EC2 컴퓨팅/스토리지 0, 서울 `t3.micro` 적격·Linux $0.013/h, 월 $1 예산 실제 비용 >$0.01 알림(수신/크레딧 경보 NOT_RUN). Django pytest 6/6, Docker 빌드·루프백 API 3종·정리 PASS.
- [aws-001](../spikes/sp-01/evidence/aws-001/summary.md): **실제 EC2 `t3.micro`/암호화 gp3 8GiB**, SSH /32·CPU standard·IMDSv2. 최초 cloud-init 충돌 후 수정 SHA 검증·수동 재실행, API 터널 **90/90**, 재부팅 자동 복귀 PASS. 제품/Neon/HTTPS 미실행.
- [aws-002](../spikes/sp-01/evidence/aws-002/summary.md): Free Plan **FREE/ACTIVE**, 예상 잔여 **USD 121.15**, 만료 **2027-02-25 19:22 KST**. 기존 월 USD 1 예산 크레딧 포함 설정을 수정해 월 USD 0.017 경보 `ALARM` 및 **Gmail 실수신 PASS**. Docker/health 재접속 PASS. 최근 Cost Explorer 0원은 잠정치.
- [aws-003](../spikes/sp-01/evidence/aws-003/summary.md): 관찰 유휴 **30.22분** 후 첫 HTTP 200·warm 30/30, 별도 Neon Singapore PG17 **TLS 60/60**, 제한된 임시 **HTTPS 180/180**(최장 21.1초 지연 1건 보존)·무토큰 403·경로 404 및 터널 정리 PASS. EC2/EBS/IPv4 개별 청구 반영은 아직 미확인.
- [aws-004](../spikes/sp-01/evidence/aws-004/summary.md): 격리 Neon `SUSPENDED` 상태에서 처음 TLS 연결+조회 **1.087초 PASS**, 자기 PostgreSQL 세션 종료 → 첫 재연결 **0.490초 PASS**, 추가 10/10. 기존 DB·컴퓨트 설정 무변경. AWS EC2 running/Free Plan USD121.15/예산 USD0.017 재조회, Cost Explorer는 여전히 `Estimated=true`.
- [aws-005](../spikes/sp-01/evidence/aws-005/summary.md): 경고 USD0.02의 직접 원인은 `IncludeCredit=False` 기준 전환과 EC2+IPv4+EBS 사용량 약 USD0.01674(예산 USD0.017 부합). Bills 예상 실제 결제 USD0.00, 17개 리전 핵심 컴퓨팅/스토리지/네트워크 조회에서 서울 1대/디스크 1개 외 0. **Cost Explorer API는 호출당 USD0.01 가능 → 추가 비용 조회용 호출 금지.**
- [aws-006](../spikes/sp-01/evidence/aws-006/summary.md): 14:51 KST Bills 예상 결제 USD0.00·상태 대기 중, Free Plan FREE/ACTIVE·잔액 변화 미반영 확인. 예산 자동 조치 **0개**, Redshift `OptInRequired`/GuardDuty `SubscriptionRequiredException` 구독 제한 분류. Cost Explorer API 재호출 없음.
- [local-migrate-001](../spikes/sp-01/evidence/local-migrate-001/summary.md): **현 개발 PC 격리 Docker** 합성 PG17 3건 백업→복원 SHA 동일, 원본 중지 후 Django 세 엔드포인트 200, 리소스 정리 PASS. 실제 보유 이전 PC/운영 DB·이미지/인증 E2E는 NOT_RUN.
- [local-migrate-002](../spikes/sp-01/evidence/local-migrate-002/summary.md): 현재 개발 PC OS/RAM/디스크·전원·원격 HTTPS 접근 조사, TCP 443 3/3 PASS. 명시적 PG17 볼륨으로 **컨테이너 삭제·재생성 후 데이터 SHA 유지**, Django 세 경로 200 PASS; 기존 익명 볼륨 2개 정리, 이번 테스트 볼륨 잔존 0. **실제 이전 장비·WAN/CGNAT·Funnel 인증/외부 HTTPS는 NOT_RUN**.
- [funnel-local-002](../spikes/sp-01/evidence/funnel-local-002/summary.md): 공식 winget `Tailscale 1.104.7` 설치·Windows 서비스 Running PASS, 계정 `NeedsLogin`; 합성 Django 루프백 프록시 토큰·Host·경로/메서드·위조 헤더 **12/12 PASS**, 고정 포트 serve HTTP 200·종료 PASS, 기존 pytest **8/8**. 실제 Funnel TLS/고정 외부 주소는 **BLOCKED_USER_AUTH**.
- [funnel-https-002](../spikes/sp-01/evidence/funnel-https-002/summary.md): **기기 연결 Running/online PASS**, `*.ts.net` 장치 DNS 확인. 합성 프록시 GET 200 후 실제 Funnel CLI 공개 구성 2회 시도 중 첫 시간 초과 FAIL, 두 번째는 **tailnet Funnel 웹 사용 승인 필요(BLOCKED_USER_APPROVAL)** 판정. 두 번 모두 Funnel/Serve `{}`·포트 리스너 종료 PASS. 공개 HTTPS 인증서는 아직 NOT_RUN.
- [funnel-https-004](../spikes/sp-01/evidence/funnel-https-004/summary.md): 사용자 `JSON editor`에서 `funnel` 노드 속성(범위 `autogroup:member`), DNS HTTPS Certificates 활성화 확인. 사전 003은 HTTPS 꺼진 상태 BLOCKED, 활성화 후 실제 Funnel HTTPS/TLS·200/403/404/405·동일 주소 로컬 앱 재시작 **9/9 PASS**. 종료 후 Funnel/Serve `{}`·포트 18889 리스너 0 및 동일 PC HTTPS 재접속 `ConnectionRefusedError` PASS. 외부 독립망·다른 장치에서의 DNS 연속성은 NOT_RUN.

## 바로 다음 작업
- 1. [AWS→로컬 이전 실행계획](AWS_TO_LOCAL_PLAN.md) T-004: **EC2/EBS/IPv4 사용량·단가 대조는 aws-005 PASS**. 월말 확정 청구·크레딧 차감 및 Cost Explorer API 자체 사용료가 공급자 결산에 반영되면 **무료 Bills UI**에서만 재조회. 합성 EC2 1대 유지, 중복 생성 금지.
- 2. SP-01 01-D: 격리 Neon 세션 단절·복귀는 aws-004 PASS. 컴퓨트 전체 장애·데이터 내구성·장애 중 정적 공개면은 **전용 안전 시나리오와 복원 검증이 있는 경우에만** 추가 시험. 기존 Neon `codygallery`는 변경하지 않는다.
- 3. T-005: 현 개발 PC 합성 Funnel HTTPS 실증은 PASS. 다음은 **실제 이전 예정 별도 PC의 하드웨어/전원·WAN/CGNAT 조사**, 독립 외부망에서 접근/공개 해제 확인, 장치별 `*.ts.net`이 AWS→로컬 전환 후 같은 공개 origin/OAuth 콜백으로 유지 가능한지 별도 합성 시험. 실 운영 도메인/Discord 앱 변경·운영 DB 이전 전 SP-04/05 검증 필수. 지금은 Funnel/Serve 설정 없음.

## 차단 및 경계
- `BLOCKED` 후보: 기존 Neon `codygallery` 용도 미확정으로 강제 장애 금지. 별도 격리 Neon의 **자기 세션 실패·재연결은 PASS**지만 컴퓨트 자체 강제 종료·데이터 복원은 안전 게이트 미설정으로 **NOT_RUN**.
- `NOT_RUN/IN_PROGRESS`: EC2 최종 결산·크레딧 차감 변화·CE API 자체 요금 반영, **독립 외부망 E2E·Funnel 부하/장기 안정성·AWS→로컬 노드 간 동일 FQDN/OAuth origin**, 실제 로컬 이전, Discord 인증(SP-05), 긴급 제거/과거 URL 차단(SP-04), URL 격리(SP-07). Redshift/GuardDuty 구독 필요 오류로 목록 조회 제한.
- D-003: Cloudflare Pages 공개면 유지 → AWS EC2 임시 백엔드 후보 → **2027-02-11 이전** 보유 로컬 컴퓨터로 이전 목표(플랜 만료 2027-02-25 19:22 KST). AWS 개별 크레딧 만료 2027-08-25는 Free Plan 종료와 별개. HTTPS 외부 접속/도메인 미정.
- 승인된 AWS 합성 EC2 **1대 실행 중**(크레딧 소모 가능), 신규 중복 생성 금지. 로컬 SSH 개인키는 Git 밖에 보관. 유료 전환·무단 자원 증설 금지; Koyeb 제외(D-002), 기존 DB/배포 삭제·장애 유발 금지.
- 비밀값·학생 정보·계정 식별자·실제 DB URL을 문서와 Git에 기록하지 않는다. 브라우저 일반 조사에는 Edge를 이용한다.
- Tailscale 정책 `nodeAttrs`의 `funnel` 허용 대상은 **`autogroup:member` 전체**, DNS HTTPS Certificates 기능도 활성 유지. 인증서 발급에 따른 장치명/Tailnet DNS 공개 CT 로그 경고를 보존. 별도 사용 승인 없이 정책을 무단 변경하거나 실제 제품 URL을 게시하지 않는다.

## 근거와 인계 갱신
- 목표: `docs/PROJECT_MAP.md`; 결정 D-003/D-004: `docs/DECISIONS.md`; 기준: `docs/TECHNICAL_VALIDATION.md`, `docs/P0_EXECUTION_PLAN.md`, `docs/AWS_TO_LOCAL_PLAN.md`.
- 정책/배포 경계: `spikes/sp-01/POLICIES.md`, `spikes/sp-01/DEPLOYMENT_GATE.md`. 원본 결과: `spikes/sp-01/RESULT.md`; 실측 `cloud-013`/`cloud-014`; AWS `aws-preflight-001`/`aws-001`/`aws-002`/`aws-003`/`aws-004`/`aws-005`/`aws-006`.
- 새 증거가 생기면 RESULT와 관련 지도/결정을 갱신한 뒤 이 파일의 완료·차단·다음 행동만 수정한다.
