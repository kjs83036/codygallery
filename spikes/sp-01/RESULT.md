# SP-01 로컬 결과 (local-001)
- 상태: 부분 성공. 전체 SP-01 NOT_RUN/미완료.
- 기준: 공개 p95 2000ms, 실제 cold p95 10000ms(제안).
- pytest 4/4, Django check 성공, Docker 비관리자 UID 1000.
- HTTP 활성 30/30, p50 4.31ms, p95 24.56ms, max 27.73ms.
- 브라우저 각 30/30, p95 LCP/카드/링크(ms): PC cold 72/73.9/105.2, PC warm 48/60.4/96.7, 모바일 cold 56/63.8/98.3, 모바일 warm 56/62.8/91.9.
- 실제 Django 컨테이너 OFF, 추천/수강생 각각 5/5 새 탭 목적지 검증 성공.
- 증거: evidence/local-001/*.csv, test-results.xml.
- 제한: loopback, 모바일 viewport만 적용, PC와 모바일 페이지가 다름, 실제 외부 링크 대신 합성 목적지, SQLite, 모의 DB 장애. 브라우저 카드/링크 측정은 Playwright 관찰 시점 근사치, LCP는 관찰 종료 시점의 값. 클라우드 실제 휴면, PostgreSQL, Discord 장애, 안전 제어, 긴급 제거 및 비용 한도 실증 NOT_RUN.
- 다음: 계정 무료 플랜/과금 경계 확인 후 동일 페이지·네트워크 조건으로 클라우드 배포 및 측정. SP-03/04/07 이후 최종 재판정.

## local-002 보완 검증
- pytest 6/6, pip check/dry-run 및 Docker 재빌드 PASS.
- 추천/수강생 × PC/모바일 × cold/warm 각 30회, 총 240/240 성공. 캐시 준비 4/4 별도.
- p95 LCP/카드/링크(ms): 추천 PC cold 68/124.3/164, warm 44/108/147.8, 모바일 cold 396/403.1/442, warm 40/87/143.8; 수강생 PC cold 60/115.2/156.3, warm 40/83.4/121.1, 모바일 cold 400/409.3/446.2, warm 36/82.4/122.
- 실제 PostgreSQL 17.12: probe 30/30(p95 25.95ms), readyz 30/30(p95 31.12ms), DB OFF 응답 15/15, DB OFF 링크 10/10, Django OFF 링크 10/10. 실험 컨테이너·네트워크 정리 성공.
- 초기 및 보완 합계 495/495 표본 성공(서로 다른 조건의 합계, 단일 통계 모집단 아님). warm 준비 4회와 단위 테스트는 별도.
- 로컬 01-B 기준 충족. 01-D 로컬 부분 충족. 클라우드 01-B/C/D 및 안전 제어/Discord, 01-A/E 전체 NOT_RUN 또는 부분 진행. SP-01 전체 미완료.
- 측정 한계: 로컬 CDN 모의 캐시, CDP 네트워크 제한, 단일 작은 SVG 재사용, 카드/링크는 자동화 관찰 근사치, 일부 DB/브라우저 실험 병행. 실제 클라우드 비교로 일반화 금지.
- 증거: evidence/local-002/, 배포 전 조건: DEPLOYMENT_GATE.md.
