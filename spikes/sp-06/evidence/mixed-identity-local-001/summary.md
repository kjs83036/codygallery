# SP-06 원문별 URL 정규화와 PostgreSQL 동시 등록 통합 (2026-12-02 KST)

- 기준 HEAD `44f887e6080ab2f9a48e76476031849c2f65914f`, 로컬 미커밋 변경. 일회용 PostgreSQL 17 Alpine, 새 internal 네트워크·전용 볼륨, 호스트 포트 미개방.
- [원시 결과](result.json) **15/15 PASS**, cleanup_confirmed=true. 기존 12건에 원문 표기 4종을 실제 각 호출에서 정규화한 20개 동시 등록 → 한 행·한 성공, 원본 이동 URL 보존, 서로 다른 쿼리 순서/해시/HTTP(S) 6개 구분 보존을 추가했다. 기존 임시 보수적 정책은 변경하지 않았다.
- `python -O spikes/sp-06/run_isolated_registration.py --output spikes/sp-06/evidence/mixed-identity-local-001/result.json` 실행. [관련 pytest 101 PASS](../../../sp-03/evidence/process-recovery-001/regression.xml)에 기존 URL 단위 시험 포함.
- 06-E 일부 PASS. 차단키 삽입과 등록의 동시 경합, 운영 API, 실제 외부 URL 연결·정책 확정·운영 마이그레이션 NOT_RUN. Neon/외부 쓰기·기존 데이터 변경 없음.
