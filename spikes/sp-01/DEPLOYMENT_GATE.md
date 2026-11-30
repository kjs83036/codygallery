# SP-01 클라우드 배포 전 게이트
상태: 로컬 측정 및 첫 무료 클라우드 배포·활성 검증 cloud-001 완료. cloud-003의 서버 UTC 계측 보강 후 cloud-013까지 Render 정식 자연 cold **10/10**을 확보했다. nearest-rank p95 **12,703.63ms**로 01-C 실험 제안 10초 기준은 FAIL이다. cloud-007 marker 오류 실행은 정식 시리즈에서 제외했다. cloud-014에서 Neon scale-to-zero 복귀 **5/5** 반복 통계도 확보했다. 이전 Pages 고유 배포 URL 접근도 확인했다. 잔여 장애·비용 검증은 미완료.
- Cloudflare Pages: public/ 합성 5개 파일 실제 배포·SHA-256 일치 확인. Windows ZIP 중첩 경로 문제는 POSIX 경로 ZIP 재배포로 해결. cloud-002에서 이전 고유 배포 URL이 계속 공개 접근 가능하고 잘못된 HTML fallback도 보존됨을 확인했다. 제거/차단은 SP-04.
- Render: Docker context spikes/sp-01, PORT 공급자 설정, 비관리자 실행. Hobby 및 카드 미등록 확인; Free $0/월 인스턴스에 실제 Django 배포 완료(Ohio). Koyeb는 카드 등록 필요라는 사용자 결정에 따라 제외.
- Neon: 기존 `codygallery` Free 프로젝트 production 브랜치 사용. 배포 전 public 테이블 0개. 마이그레이션/데이터 쓰기 없이 SELECT 1로 연결 확인. DB URL은 Render 비밀 환경변수로만 보관(TLS 필수). cloud-002와 cloud-014에서 실제 Suspend compute → Start compute와 `/readyz/`를 연결해 scale-to-zero 복귀 5회를 확보했다(총 응답 p50 3.22초, p95 3.26초). 기존 프로젝트의 실험 전용 여부가 확정되지 않아 강제 장애는 미실행.
- SP01_ENV=cloud, DJANGO_SECRET_KEY(50자 이상·5종 이상 문자·`django-insecure-` 접두사 금지), ALLOWED_HOSTS(정확한 호스트), DATABASE_URL은 공급자 비밀 설정에만 보관. 값은 저장소/로그에 기록 금지. 운영형 설정은 Security/CSRF/X-Frame 미들웨어, HTTPS redirect, secure cookie, 1시간 HSTS를 켠다. `check --deploy`의 HSTS 하위 도메인/브라우저 preload 경고(W005/W021)는 실제 커스텀 도메인과 모든 하위 도메인의 HTTPS 보장이 확정되기 전까지 의도적으로 보류하며, CI는 그 둘 외 `security.W*` 경고를 허용하지 않는다.
- /healthz/ DB 독립, /readyz/ DB 실제 조회, /probe/ Django marker와 X-Spike 확인.
- 휴면 측정은 공급자 증거와 최초 요청을 연결하고 10회 이상 확보. 모의 재시작과 실제 휴면 구분. readiness/자동 헬스체크가 DB를 깨우는지 확인. 인위적 상시 깨우기 금지.
- 01-B: 두 페이지, PC/mobile × cold/warm 각 30회, 동일 fixture/프로필. 실제 모바일 기기와 인터넷 조건은 별도.
- 01-C: cold p95 10초 제안, 실패/타임아웃 보존. Neon DB 지연은 /readyz/ Server-Timing과 HTTP elapsed 분리.
- 01-D: Render 실제 Suspend 중 Pages 링크/이미지 10/10 PASS, 이후 Resume·Neon 준비 조회 200 확인(cloud-001). Cloudflare 이전 고유 배포 URL 우회 위험은 cloud-002에서 확인. Neon 실제 실패는 기존 프로젝트 용도 확인 전 보류, Discord 실패는 SP-05, 안전 제어·긴급 제거는 SP-04에서 검증.
- 01-E: 실측 합성 cold 전송량 최대 5,699B. 50/200/1000 방문/일에 1페이지 및 30일이면 약 8.55/34.19/170.97MB(십진, 캐시 무시). Pages Free 월 500 빌드 및 배포 보존(30일, 최근 100개+현재 production 유지), Render 15분 spin-down/750시간과 결제수단 없는 한도 초과 시 중단 정책을 공식 문서로 재확인했다. 동일 SVG 재사용한 작은 fixture이며 실제 사진·다중 페이지·봇·API·백업·전송 비용은 추가 산정 필요.
- cloud-001 외부 응답 바이트와 정책 한도로 01-E 예비 시나리오 계산 완료: 페이지 자산 HTML+CSS+SVG 5,699B, 30일 방문 50/200/1000회당 8.55/34.19/170.97MB(캐시 무시). 20건/일 이상 변경마다 Pages 발행하면 월 500 빌드 가정 초과. 매 방문 DB 조회는 Neon compute 병목 위험. 상세 가정/원본: RESULT.md 01-E 및 evidence/cloud-001/cost_scenarios.csv. 비용 경보 자동 설정·한도/이미지·백업·예약 작업 실증 미완료.
- Cloudflare Workers Free 활성/카드 없음, Render Hobby/카드 없음, Neon Free $0/month 및 1GB/100 compute hours/10 branches/5GB 전송 비교 한도 재확인. Neon의 결제수단 상태 자체는 미확인. 서비스 약관, 예약/격리/객체 저장 및 초과 대응은 미완료. 카드 등록/유료 전환 금지. 실제 계정 관찰은 POLICIES.md 참조.
- 후속 사용자 실행 지시로 Cloudflare Pages `codygallery-sp01`과 Render Free `codygallery-sp01-api`를 실제 생성·배포했다. Render 자연 휴면 10회와 Neon scale-to-zero 5회 반복 통계는 완료됐고 나머지 안전성·장애·비용 검증은 끝나지 않았다. 증거는 RESULT.md cloud-001~cloud-014 참조.
