# SP-01 클라우드 배포 전 게이트
상태: 로컬 측정 완료, 실제 클라우드 검증 NOT_RUN.
- Cloudflare Pages: public/ 동일 바이트 업로드. Workers Free/정적 자산은 별도 비교. 이전 배포 주소 제거는 SP-04.
- Render: Docker context spikes/sp-01, PORT 공급자 설정, 비관리자 실행. Hobby 및 카드 미등록 확인; 배포 직전 무료 인스턴스와 초과 대응 재확인. Koyeb는 카드 등록 필요라는 사용자 결정에 따라 제외.
- Neon: 별도 합성 DB Free, 직접 연결 URL 사용, TLS 필수. 실제 계정의 저장/compute/전송 한도와 중단 정책 확인.
- SP01_ENV=cloud, DJANGO_SECRET_KEY(32자 이상), ALLOWED_HOSTS(정확한 호스트), DATABASE_URL은 공급자 비밀 설정에만 보관. 값은 저장소/로그에 기록 금지.
- /healthz/ DB 독립, /readyz/ DB 실제 조회, /probe/ Django marker와 X-Spike 확인.
- 휴면 측정은 공급자 증거와 최초 요청을 연결하고 10회 이상 확보. 모의 재시작과 실제 휴면 구분. readiness/자동 헬스체크가 DB를 깨우는지 확인. 인위적 상시 깨우기 금지.
- 01-B: 두 페이지, PC/mobile × cold/warm 각 30회, 동일 fixture/프로필. 실제 모바일 기기와 인터넷 조건은 별도.
- 01-C: cold p95 10초 제안, 실패/타임아웃 보존. Neon DB 지연은 /readyz/ Server-Timing과 HTTP elapsed 분리.
- 01-D: OFF/DB 실패/Discord 실패, 안전 제어 정상 조건 및 SP-04 점검 전환은 실제 환경에서 별도 검증.
- 01-E: 실측 합성 cold 전송량 최대 6599 B. 50/200/1000 방문/일에 1페이지 및 30일이면 약 9.90/39.59/197.97 MB(십진, 캐시 무시). 동일 SVG 재사용한 작은 fixture이며 실제 사진·다중 페이지·봇·API·백업·전송 비용은 추가 산정 필요.
- Cloudflare Workers Free 활성/카드 없음, Render Hobby/카드 없음, Neon Free 확인. Neon의 결제수단 상태 자체는 미확인. 서비스 약관, 예약/격리/객체 저장 및 초과 대응은 미완료. 카드 등록/유료 전환 금지. 실제 계정 관찰은 POLICIES.md 참조.
- 사용자는 클라우드 검증 전까지 작업하라고 지정했다. 실제 리소스 생성은 이번 범위 제외.
