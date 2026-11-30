# SP-03 — 정적 발행 원자성

- 기준: [`TECHNICAL_VALIDATION.md` 03-A~F](../../docs/TECHNICAL_VALIDATION.md), [`P0_EXECUTION_PLAN.md`](../../docs/P0_EXECUTION_PLAN.md).
- **IN_PROGRESS:** `local-publish-001`은 **현재 개발 PC의 로컬 파일·HTTP 포트**로 합성 발행기 일부를 검증한다. PostgreSQL outbox와 연동, 실제 Cloudflare Pages 배포·전파/캐시, 다중 프로세스·다중 노드 경쟁 제어, 25/100/1000개 성능 30회는 **NOT_RUN**이다.
- 불변 스냅샷(HTML·catalog), 해시가 포함된 활성 manifest를 `os.replace`로 교체한다. 발행 중 예외는 활성본을 유지하며 오래된 버전 발행을 거부한다. 안전 게이트는 별도 SP-04가 담당한다.

## 로컬 실행

기존 Python 3.12 / pytest 가상환경에서 `python -m pytest spikes/sp-03/tests -q --junitxml=spikes/sp-03/evidence/local-publish-001/test-results.xml` 실행. 서버는 테스트 중 `127.0.0.1`의 임시 포트만 사용하며 종료된다. 공개 URL은 실제 접속 대상이 아닌 `https://example.invalid/*` fixture만 수용한다.

**한계:** 현재 경합 잠금은 **단일 프로세스**에만 유효하며 실제 CDN/Pages의 활성화 원자성은 검증하지 않는다. 스냅샷 저장소를 직접 공개해서는 안 되며, 이미 외부에 공개된 과거 배포 URL과 캐시는 SP-04에서 별도로 처리해야 한다. [결과](RESULT.md).
