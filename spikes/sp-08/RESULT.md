# SP-08 결과 — 합성 안전 이미지와 반응형 공개 카드

- 상태: **IN_PROGRESS** (`G-002/T-003` 부분 증거). 실서비스 공개·P1 완료 상태가 아니다.
- 실행: 2026-12-01 KST, Windows 10 / Python 3.11.3 + Pillow 9.5.0 WebP 지원, 독립 재검증 Python 3.12 + Pillow 12.3.0/pytest 9.2.0, 기존 Playwright 환경의 Microsoft Edge headless. 외부 요청·서비스 배포·업로드 없음.
- 기준: [SP-08 08-A~E](../../docs/TECHNICAL_VALIDATION.md), [P0 실행 계획](../../docs/P0_EXECUTION_PLAN.md), [IMG/SEC/UI 요구사항](../../docs/codigallery-requirements-v1.1.md).
- 원시 증거: [local-001](evidence/local-001/summary.md); `unittest.json`·`unittest.txt`·`pytest-3.12.xml`·`metrics.json`·`browser.json`·PC/모바일/라이트 캡처.
- 2026-12-02 후속: [local-003](evidence/local-003/summary.md) Windows 네이티브 포함 RSS 및 2개 동시 처리·Pillow 12.3.0 압축 후보 12건, [local-004](evidence/local-004/summary.md) **pytest 14 passed/27 subtests, Edge 27/27 PASS**. 등록/신고는 합성 안내 모달만 구현했다.

| 케이스 | 실제 확인 | 판정 및 한계 |
|---|---|---|
| 08-A | JPG/PNG/WebP 재인코딩, 5,000,000바이트 수용·초과 거부, 형식 위조·손상·비허용 형식·20MP PNG 헤더·경로 조작 차단, 해시 파일 저장/실패 시 파일 보존 | **PASS (합성 로컬)**. 지원 중인 최신 디코더/실제 업로드 서버 격리 **NOT_RUN** |
| 08-B | 기본 이미지, 업로드 우선순위, 지연 캡처 무시, 교체·기본 복귀·삭제 및 과거 백업 참조 차단 메모리 모형 | **PASS (메모리 모형)**. 실제 DB·객체 저장소·CDN·복원 연동 **NOT_RUN** |
| 08-C | 스크립트형 제목/소유자·URL 쿼리 이스케이프, 위험 scheme 거부, Edge 키보드 Enter 새 탭·원래 탭 유지·`opener=null`, JS 오류/XSS 대화 상자 0 | **PASS (합성 정적/로컬 Edge)**. 실제 SP-06 URL 정책 통합 **NOT_RUN** |
| 08-D | 1440/800/390px 각각 4/3/1열, 16:9, 가로 넘침 없음, 긴 제목·소개, 기본 다크·수동 라이트·새로고침 지속, 빈/대기/오류 화면 | **PASS (대표 카드)**. 등록/프로필 모달 및 포커스 복원, WCAG 전범위 **NOT_RUN** |
| 08-E | 고정 RGB 960×540 fixture를 JPG/PNG/WebP로 만들어 640/960 해상도 × 품질 70/85 출력 12건. 원본/출력 SHA·크기·CPU/벽시계·Python heap peak 기록 | **PASS (합성 용량·시간)**. 실사진 화질·동시 부하·네이티브 RSS·클라우드 전송 **NOT_RUN** |

**08-D 후속 부분 PASS:** 최신 Edge 320~1440px 8개 폭의 1/3/4열·16:9·overflow 없음, 신고 버튼 위치, 합성 등록/신고 모달 Enter/Escape·포커스 복원·모달 내부 텍스트 이스케이프·320px 수용 **27/27 PASS**. 실제 양식·권한·다른 브라우저·전체 WCAG는 NOT_RUN.

**08-E 후속 부분 PASS:** 기존 12종 후보의 Python 3.12/Pillow 12.3.0 재측정 및 4,194,304픽셀 합성 JPEG의 1개/2개 동시 WebP 출력 SHA 동일. Windows Peak Working Set **81,940,480B / 137,338,880B**. 측정은 네이티브 메모리 관찰이며 강제 할당 한도·동시 부하 안전성·실사진 품질은 NOT_RUN.

**고정 기준:** 이번 실험은 TBD-08의 5MB를 **5,000,000바이트**로 해석했다. 16MP, 중앙 크롭, 출력 크기 및 압축 품질은 잠정 비교 후보로서 운영 결정이 아니다. `process_image()` 기본 출력은 640×360/품질 85이며 후보별 품질 채택은 보류한다.

**추가 안전 고려:** 원래 실험은 기존 Pillow 9.5.0을 사용했으며 Pillow 12.3.0의 별도 단위 검증도 **12 passed / 27 subtests passed**다. 이것으로 운영 sandbox를 검증한 것은 아니며, 인메모리 5MB 업로드·디코딩은 실제 다중 사용자 처리의 RSS 상한을 입증하지 않는다. 백업 후 복구한 이전 이미지가 실제 CDN/과거 배포에서 재노출되지 않는지는 SP-04/09가 담당한다.

**후속:** 실제 업로드·다운로드 경계를 만든 후 P1 08-A/B 재검증, 등록 모달·접근성·제품 정보 레이아웃 구현 후 P1 08-C/D 재검증, 대표 사진/스케일 조건에서 08-E 재측정. 변경 전 사용자 정책의 소개 입력 여부·이미지 표시 상세는 요구사항과 최신 사용자 합의를 확인한다.
