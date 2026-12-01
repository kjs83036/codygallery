# SP-12 — 합성 자동 캡처 정책·로컬 브라우저 위험 검증

- 기준: [SP-12-A~D](../../docs/TECHNICAL_VALIDATION.md), [P0 실행 계획](../../docs/P0_EXECUTION_PLAN.md), 요구사항 `IMG-01/03~05`, `SEC-04`.
- 상태: **IN_PROGRESS**. [실행 결과](RESULT.md), [local-002 증거](evidence/local-002/summary.md). 현재 검증은 소유한 `127.0.0.1` 합성 페이지와 메모리 정책 모형에 한정되며, 외부 URL 자동 캡처를 서비스에 연결할 수 없다.

## 구성 및 실행

`capture_policy.py`는 실제 DB와 독립된 합성 작품의 자동 **7일**, 소유자 수동 **24시간**, 업로드 우선·실패 시 유지·삭제 및 URL 변경 후 오래된 결과 폐기, 단일 활성 작업 규칙을 메모리와 스레드 잠금으로 검사한다. 호출자가 제공하는 정수 Unix 시각은 신뢰된 검증 입력이라는 가정이다. 실제 서버 인증·영속 DB·여러 호스트 간 잠금은 구현하지 않는다.

`capture_local.py`는 외부 페이지를 탐색하지 않고, 실행 중 생성한 소유 루프백 HTTP 서버 2개만 사용한다. 설치된 Playwright/Microsoft Edge headless로 문서·이미지·스크립트·iframe 요청을 추적하고, 별도 소유 canary로 향하는 요청을 차단한다. `route.continue_()`가 HTTP 리다이렉트의 다음 요청을 다시 검증하지 않는 동작을 관찰해, 허용 fixture는 응답 헤더를 확인한 뒤 **모든 3xx를 403으로 거부**하도록 제한했다. 이는 로컬 브라우저 라우팅 검증이며 OS 네트워크·메타데이터·내부망 격리 수단이 아니다.

20초 실행시간과 1MiB PNG는 **시험 후보**다. 작은 이미지와 무작위 노이즈 대형 이미지를 비교해 출력 상한 처리를 평가하지만, 브라우저 자체 CPU/RAM 한도·프로세스 강제 종료·전체 페이지 요청 전송량 제한은 미구현이다. `cost_model.py`는 측정한 작은 PNG 크기로 작품 25/100/1000개와 수동 요청 하루 0/5/20/100건의 단순 일평균 작업·이미지 전송량 12종을 산출한다. 공급자 청구액·무료 적합성은 계산하지 않는다.

기존 가상환경에서 다음 명령으로 새 증거 경로를 지정해 재현한다. 기존 증거 파일은 덮어쓰지 않는다.

```powershell
& "$env:USERPROFILE\Documents\Codex\venvs\codygallery-sp01\Scripts\python.exe" spikes/sp-12/capture_local.py --output spikes/sp-12/evidence/<새-run>/browser.json
& "$env:USERPROFILE\Documents\Codex\venvs\codygallery-sp08\Scripts\python.exe" spikes/sp-12/cost_model.py --browser-result spikes/sp-12/evidence/<새-run>/browser.json --output spikes/sp-12/evidence/<새-run>/cost.json
& "$env:USERPROFILE\Documents\Codex\venvs\codygallery-sp08\Scripts\python.exe" -m pytest spikes/sp-12/tests -q
```

## 남은 공개 게이트

- **12-A:** 실제 운영 예정 독립 실행 환경에서 문서·하위 요청·redirect·DNS 재바인딩·브라우저/OS 수준 사설망·metadata·DB·비밀 접근 금지. 로컬 라우팅 검증을 네트워크 격리 완료로 해석하지 않는다.
- **12-B:** CPU/RAM/전송량·프로세스 강제 종료와 실제 동시성 1개 격리, 실패 후 누수 검사, 무료 공급자 자원·요금 실증.
- **12-C:** DB 트랜잭션과 여러 worker의 예약 경쟁·소유자 인증·실제 이미지 저장/발행·SP-04/09 삭제/복원과 연결한 최신 revision 검사.
- **12-D:** 실제 품질 이미지 및 대표 페이지의 시간/용량, 재시도·실패율, 무료 요금제 한도와 P1 검사기 자원 독립성 검증.

따라서 자동 캡처는 **P2 공개 BLOCKED**다. 현재 화면·업로드·P1 URL 검사와 연결하지 않는다.
