# SP-02/03 별도 소비자 프로세스 비정상 종료와 재실행 (2026-12-02 KST)

- 기준 HEAD `44f887e6080ab2f9a48e76476031849c2f65914f`, 로컬 미커밋 변경. 로컬 `postgres:17-alpine` 일회용 DB, 새 internal 네트워크 및 전용 볼륨, 호스트 포트 미개방, 루프백 HTTP만 사용했다.
- [원시 결과](result.json) **32/32 PASS**, cleanup_confirmed=true. 기존 28개 검증에 실제 별도 Python 프로세스의 ACK 직전 `os._exit(73)`, lease 만료 전 독립 재실행 거부, 만료 후 독립 프로세스 2개 동시 재실행 중 1개만 ACK·스냅샷 증가 0, 최종 DB/공개 HTTP 일치 4개를 추가했다. 종료와 재기동은 실제 프로세스이며 lease 시각은 기존 실험의 가상 시계를 사용했다.
- [SP-03/04/06 관련 pytest 회귀](regression.xml) **101 PASS**. 실행: `python -O spikes/sp-03/outbox_rehearsal.py --output spikes/sp-03/evidence/process-recovery-001/result.json`, 기존 개발 가상환경 Python으로 `-m pytest spikes/sp-03/tests spikes/sp-04/tests spikes/sp-06/tests -q --junitxml=spikes/sp-03/evidence/process-recovery-001/regression.xml`.
- 범위: 02-B/03-B/C 일부 PASS. 실제 시간 기반 lease/외부 scheduler/휴면/재시도 상한/알림/다중 호스트 및 분리 저장소 원자적 CAS는 NOT_RUN. 발행 잠금 보유 중 강제 종료·잠금 회수도 미검증. 기존 운영 DB·Neon·Cloudflare 접근 없음.
