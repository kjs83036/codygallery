# SP-08 — 이미지 업로드·반응형 카드 P0 합성 실험

- 목표: [T-003](../../docs/PROJECT_MAP.md), [08-A~E 검증 계약](../../docs/TECHNICAL_VALIDATION.md), [P0 축소 계획](../../docs/P0_EXECUTION_PLAN.md).
- 범위: 실제 사용자·사이트·DB·클라우드를 사용하지 않는 합성 이미지 처리 및 정적 카드 화면. 제품 업로드·자동 캡처·실제 발행 연동은 아니다.
- 결과: [RESULT.md](RESULT.md) 및 [local-001 증거](evidence/local-001/summary.md). 전체 **IN_PROGRESS**.
- 후속 [local-003 네이티브 포함 RSS·동시 처리](evidence/local-003/summary.md), [local-004 320px~데스크톱·합성 안내 모달](evidence/local-004/summary.md) 검증도 완료했다. 등록/신고 서버 연동은 아직 없다.

## 고정한 입력·출력 조건

| 항목 | 실험 설정 | 성격 |
|---|---|---|
| 이미지 바이트 | 최대 **5,000,000 bytes** (5 MB, 십진) | TBD-08 최종 규격 미확정, 이 실험에서 고정 |
| 업로드 형식 | JPG/JPEG, PNG, WebP; 디코더 결과와 확장자 일치 필수 | IMG-02 |
| 입력 픽셀 | 최대 16,000,000 pixels, 단일 프레임 | 사전 비교 후보, 추후 조정 가능 |
| 출력 | 가운데 크롭 후 640×360/960×540 WebP, 품질 70/85 | 사전 비교 후보, 16:9 카드 |
| 원본 메타데이터 | EXIF 방향 처리 후 EXIF/ICC/문자열 등 출력 비전파 | 안전 재인코딩 후보 |
| 저장 | 처리된 바이트의 SHA-256 이름 + `.webp` | 사용자 파일명 경로로 사용하지 않음 |
| UI | PC 4열 / 태블릿 3열 / 모바일 1열, 시스템/수동 테마 | 대표 카드 검증 후보 |

`process_image.py`는 `bytes` 입력을 먼저 검사하고 Pillow로 `verify()`와 `load()`를 수행한 뒤 새 WebP 바이트를 만든다. 실패하면 출력 경로를 변경하지 않으며 `save_object()`가 해시 이름으로 임시 파일 후 원자 치환한다. **파일시스템 디렉터리는 신뢰된 호출자가 정한다.** 이미지 디코더의 실제 프로세스 격리, 업로드 요청 인증·rate limit, 저장소 ACL, 최신 삭제·차단 원장은 구현하지 않았다. 운영에 적용하기 전에 지원 중인 Pillow 버전, sandbox와 실제 저장소 경계를 별도 점검해야 한다.

`image_state.py`는 업로드가 캡처보다 우선하고 이전 revision의 지연 작업·삭제된 이미지의 과거 백업 공개를 거절하는 **메모리 모형**이다. 실제 DB 트랜잭션과 SP-09 복원, SP-04의 CDN 이전 URL 차단을 대신하지 않는다.

`render_cards.py`는 URL의 HTTP(S) scheme/자격정보/제어 문자 최소 검증과 HTML 속성·본문 이스케이프를 적용한다. 실제 URL 동일성·DNS·외부 접속 여부 검사는 SP-06/07이다. 공개 카드 링크에는 `target="_blank" rel="noopener noreferrer"`를 사용하며 외부 이동 서버를 경유하지 않는다. 예시는 `.invalid` 합성 도메인만 포함하며 브라우저 테스트는 외부 요청을 모두 차단한다.

합성 화면의 `static/dialog.js`는 등록·신고 **안내만** 표시하며 실제 요청은 전송하지 않는다. 네이티브 dialog의 Enter·Escape·닫기·원래 버튼 포커스 복원을 Edge에서 확인했다. 작품명은 속성 이스케이프와 `textContent`로 표시하고, 신고 버튼은 링크 바깥에 둔다. 실제 등록/신고 권한 및 폼은 SP-05/제품 단계에서 재검증한다.

대표 4개 카드 중 **3개는 소개가 없고**, 1개만 매우 긴 소개를 가진 경계 fixture다. 실제 서비스는 소개를 필수로 요구하지 않으며, 이 문구와 화면은 최종 제품 UX 사양을 확정하지 않는다. 스크립트 형태의 제목·소유자 표시도 이스케이프 확인을 위한 합성 입력이다.

## 재실행 방법

첫 실행은 Windows 개발 환경에서 Python 3.11 + 기존 Pillow 9.5.0(WebP 지원)으로 수행했다. 일반 Python 3.12에는 Pillow가 없어 기존 Python 3.11을 선택했다. 이후 **별도 가상환경의 Python 3.12 + `requirements.txt`에 고정한 Pillow 12.3.0 + pytest 9.2.0**으로 동일 경계 테스트를 추가 통과했다. 실행/재실행은 저장소 루트에서:

```powershell
py -3.11 spikes/sp-08/run_tests.py --output spikes/sp-08/evidence/local-001/unittest.json
py -3.11 spikes/sp-08/render_cards.py
py -3.11 spikes/sp-08/measure_candidates.py --output spikes/sp-08/evidence/local-001/metrics.json
& "$env:USERPROFILE\Documents\Codex\venvs\codygallery-sp01\Scripts\python.exe" spikes/sp-08/browser_probe.py --output spikes/sp-08/evidence/local-001/browser.json
& "$env:USERPROFILE\Documents\Codex\venvs\codygallery-sp08\Scripts\python.exe" -m pytest spikes/sp-08/tests -q --junitxml=spikes/sp-08/evidence/local-001/pytest-3.12.xml
```

`browser_probe.py` 명령은 기존 Playwright 가상환경과 **로컬 Microsoft Edge headless**를 사용한다. 127.0.0.1에 임시 HTTP 서버를 열고 종료하며, 외부 요청은 브라우저 route에서 중단한다. Edge를 사용한 P0 화면 검증은 운영 브라우저 전체 호환성을 뜻하지 않는다. 생성 HTML은 `sample_cards.html`, `sample_empty.html`, `sample_pending.html`, `sample_error.html`이다.

후속 검증은 같은 Python 3.12 가상환경에서 `memory_probe.py --output spikes/sp-08/evidence/<새-run>/memory.json`로 실행한다. 4MP 합성 이미지를 별도 자식 프로세스에서 단일·동시 2건 처리하며 Windows 네이티브 Working Set 최대치를 기록한다. `browser_probe.py`도 새로운 evidence 폴더를 지정한다. 원시 결과를 덮어쓰지 않는다.

## 남은 확인

- **P1 실연동:** 업로드 요청과 이미지 객체 저장·교체·삭제, 레이스, 공개 발행 및 SP-04/09 안전 기록, 실제 사용자 권한 확인.
- **P1 UI:** 합성 안내 모달·320px/태블릿 경계 일부 PASS. 실제 등록/신고 폼·권한/프로필/관리 흐름, WCAG 전범위, 다른 브라우저는 NOT_RUN.
- **품질·자원:** 단일·2개 동시 처리의 Windows RSS 관찰만 PASS. 실사진 화질, 악성 이미지 corpus, 네이티브 메모리 강제 상한·작업 격리/부하, 정적 저장소·CDN 전송과 비용은 NOT_RUN.

이번 증거는 P0 기술 위험의 일부만 검증하며, P1 구현/공개 승인으로 사용할 수 없다.
