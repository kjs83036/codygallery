# SP-10 10-C 격리 안전 롤백 재실행 (2026-12-01 KST)

- [원시 JSON](result.json) · [실행기](../../run_signed_rollback_rehearsal.py). 기존 003과 구분된 **새 일회용 PostgreSQL17 컨테이너**에서 실행했고 결과 **26/26 PASS**, container_cleanup_confirmed=true, 실패 코드 없음.
- --network none, 외부 DB 포트 공개 없음, 임시 DB/키/HTTP 서버. 합성 안전 sequence·서명 원장·신뢰 하한을 통한 과거 URL 재노출 거부, 비호환 스키마 2↔3 rollback 거부 및 호환 버전 복귀의 기존 계약을 독립 실행으로 재확인했다.
- **NOT_RUN:** 운영 CDN의 이전 고유 URL 차단, 실제 제품 Django 스키마·영구 키와 외부 독립 신뢰 하한, Cloudflare/AWS 배포 변경. 기존 60초 제거 FAIL·D-009 관리자 예외 ACCEPTED_RISK 유지.

판정: **격리 10-C 재현 PASS / 운영 안전 롤백 NOT_RUN**.
