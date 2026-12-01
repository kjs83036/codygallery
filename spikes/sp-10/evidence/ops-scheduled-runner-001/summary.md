# SP-10 10-D 30분 예약 독립 모니터 설정 및 로컬 사전 실증 (2026-12-01)

- 대상: 기존 합성 Cloudflare Pages canonical HTTPS GET 전용, 고정 fixture SHA-256. 실사용 운영 앱이나 Cloudflare 설정에는 쓰지 않았다.
- 설정: `.github/workflows/sp10-external-monitor-readonly.yml`에 기존 수동 실행과 함께 **매시 7분·37분** 예약을 추가했다. `main` 한정, `contents: read`, checkout 자격증명 미보존, 실패 포함 artifact 보관 7일. 배포·토큰·Discord 전송은 없다.
- 사전 실증: [원시 결과](local-preflight/result.json) · [HTTPS CSV](local-preflight/samples.csv) · [SQLite 감사 이력](local-preflight/journal.json). 2026-12-01 07:01 UTC의 실제 HTTPS **3/3 HTTP 200·SHA 일치**, 서로 다른 Python 프로세스 **2개**, 조건 **5/5 PASS**, 정상 관찰이라 감사 항목 0건. 로컬 임시 SQLite 바이너리는 저장하지 않았다.
- 검증: SP-10 전체 Python 회귀 **159/159 PASS**, Git 변경 공백 검사 PASS. 예약 이벤트 실제 발화·GitHub 측 주기적 반복·모니터 간 영속 상태는 아직 **NOT_RUN**이며, 실제 Discord 알림·전체 클라우드 OFF·제품 공개도 **NOT_RUN**이다. GitHub 스케줄은 지연되거나 누락될 수 있고 실행 간 SQLite가 이어지지 않으므로 30분 감시 SLA 또는 누락 없는 지속 감시는 보장하지 않는다.
