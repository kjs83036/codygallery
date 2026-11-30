# SP-03 — 정적 발행 원자성

- 기준: [`TECHNICAL_VALIDATION.md` 03-A~F](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `local-publish-001`의 로컬 HTTP 기초 시험에 이어 `outbox-local-007`에서 격리 PG17 outbox와 연결했다. 같은 파일시스템의 복수 프로세스 발행 잠금도 로컬 검증했다. 실제 Cloudflare Pages 배포·전파/캐시, 다중 호스트 원자적 CAS, 25/100/1000개 성능 30회는 **NOT_RUN**이다.
- 불변 스냅샷(HTML·catalog), 해시가 포함된 활성 manifest를 `os.replace`로 교체한다. 발행 중 예외는 활성본을 유지하며 오래된 버전 발행을 거부한다. 안전 게이트는 별도 SP-04가 담당한다.

## 로컬 실행

기존 Python 3.12 / pytest 가상환경에서 `python -m pytest spikes/sp-03/tests -q --junitxml=spikes/sp-03/evidence/local-publish-001/test-results.xml` 실행. 서버는 테스트 중 `127.0.0.1`의 임시 포트만 사용하며 종료된다. 공개 URL은 실제 접속 대상이 아닌 `https://example.invalid/*` fixture만 수용한다.

**한계:** 경합 잠금은 단일 PC의 **공유 로컬 파일시스템**에만 유효하며, 비정상 종료 뒤 잠금 디렉터리가 남으면 운영자 확인 전까지 발행을 차단한다. 실제 CDN/Pages의 활성화 원자성은 검증하지 않았다. 스냅샷 저장소를 직접 공개해서는 안 되며, 이미 외부에 공개된 과거 배포 URL과 캐시는 SP-04에서 별도로 처리해야 한다. [결과](RESULT.md).

DB outbox와 로컬 HTTP를 연결하는 후속 통합 실험은 [OUTBOX_INTEGRATION.md](OUTBOX_INTEGRATION.md) 및 [실험 결과](RESULT.md)를 참고한다.
