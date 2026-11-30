# SP-08 `local-001` — 합성 이미지·정적 카드 결과

- 날짜: 2026-12-01 KST (JSON의 실행 시간은 UTC).
- 기준 코드: 시작 전 Git HEAD `8d9d4bcb1e976f931319665e4093b56e9e108c0b`; 본 SP-08 파일은 **아직 미커밋 상태에서 실행한 로컬 검증**이다. 추후 HEAD와 혼동하지 않는다.
- 환경: Windows 10 19045, Python 3.11.3/Pillow 9.5.0(WebP True) 및 별도 Python 3.12/Pillow 12.3.0/pytest 9.2.0, 기존 Playwright 가상환경, 설치된 Microsoft Edge headless. 네트워크: loopback 서버만 사용, 외부 브라우저 요청 거부.

## 검사 결과

- [`unittest.json`](unittest.json), [`unittest.txt`](unittest.txt): **12/12 PASS**, 실패 0·오류 0·skip 0. JPG/PNG/WebP, 5MB 정확 경계/초과, 위조/손상·큰 픽셀, 경로, 메타데이터 재인코딩, 참조 revision/삭제·복구, HTML 속성/스크립트 이스케이프.
- [`pytest-3.12.xml`](pytest-3.12.xml): **12 passed / 27 subtests passed**, 별도 Python 3.12·Pillow 12.3.0·pytest 9.2.0 환경. Python 3.11 원본 테스트 결과와 구분한다.
- [`browser.json`](browser.json): **14/14 PASS**. 1440px=4열, 800px=3열, 390px=1열과 각 16:9, 가로 넘침 없음. 시스템 다크/수동 라이트/재방문 보존, 키보드 포커스·Enter로 새 탭, opener 분리, 정적 empty/pending/error 상태, JS 오류·XSS 대화 상자 0건. 브라우저 route가 외부 네트워크 요청을 차단함.
- 화면: [`cards-1440.png`](cards-1440.png), [`cards-390.png`](cards-390.png), [`cards-light-390.png`](cards-light-390.png). 모바일 헤더는 서비스명·테마 1행, 메뉴 2행에 한 줄 배치하도록 보정한 뒤 재촬영했다. 기본 대표 카드의 소개는 비워 두고 긴 소개는 별도 경계 fixture로 유지했다.
- [`metrics.json`](metrics.json): 3종 입력 × 2개 출력 해상도 × 2개 품질 **12건 성공**, 각 원본·출력 SHA-256 및 wall/CPU 시간, Python heap peak 기록.

## 이미지 바이트 관찰

고정 960×540 RGB 합성 패턴(실사진 아님)의 출력 크기:

| 출력 후보 | 입력 JPEG에서 | 입력 PNG에서 | 입력 WebP에서 |
|---|---:|---:|---:|
| 640×360 / q70 | 99,012 B | 101,530 B | 97,754 B |
| 640×360 / q85 | 132,462 B | 134,220 B | 130,854 B |
| 960×540 / q70 | 201,550 B | 209,140 B | 202,176 B |
| 960×540 / q85 | 268,778 B | 285,154 B | 260,176 B |

위 패턴에서 640×360/q70 후보는 약 98~102KB다. **전송량 가설의 입력값**으로만 사용한다. 실제 작품의 화질 손실·카드 선명도를 평가한 수치는 아니며 이 숫자로 최종 품질 정책을 확정하지 않는다. `metrics.json`의 `python_heap_peak_bytes`는 tracemalloc 추정으로 Pillow의 네이티브 할당을 포함하지 않는다. 단일 순차 실행이므로 부하·RSS 상한 근거가 아니다.

## 판정 경계

08-A/C의 오프라인 안전·08-D 대표 반응형, 08-E 계측은 부분 **PASS**. 08-B의 삭제/최신 복원은 메모리 모형에서만 **PASS**. 실제 사용자 인증·이미지 스토리지/트랜잭션·CDN/백업 복구, 등록 모달·광범위 접근성, 실제 클라우드 비용과 운영 디코더/격리 조건은 **NOT_RUN**. SP-08 전체는 **IN_PROGRESS**를 유지한다.
