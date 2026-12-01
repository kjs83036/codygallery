# SP-11 — 로컬 합성 클릭·정적 탐색 P2 실험

- 상태 **IN_PROGRESS**. [기술 검증 계약 SP-11](../../docs/TECHNICAL_VALIDATION.md), [실행계획 SP-11](../../docs/P0_EXECUTION_PLAN.md), [시험 결과](RESULT.md).
- 목표: 사용자 클릭이 외부 링크의 기본 새 탭 이동을 기다리게 하지 않고, 최근 7일 유효 클릭·동점 등록일·검색·12개 단위 로딩을 제공할 수 있는지 합성 환경에서 시험한다.
- 범위: **일회용 SQLite·Node 모의 DOM/전송만 사용.** 외부 DNS/HTTP, Discord/Cloudflare/AWS/Neon, 유료 서비스, 기존 학생/운영 데이터에 쓰지 않는다. SP-08 화면/파일에 연결하지 않는다.

## 구성

- [`click_collector.py`](click_collector.py): 서버가 P1의 7일 방문 쿠키를 서명 검증한 뒤 전달하는 **HMAC 방문자 digest만** 수락하는 SQLite 계약. 작품 ID·현재 revision·공개 상태·POST·직접 사용자 활성화 후보를 검사한다. 동일 방문자·작품 24시간 미만 재클릭은 제외하고 동시 경합은 `BEGIN IMMEDIATE`로 하나만 성공시킨다. URL revision 변경 시 과거 클릭은 인기순에서 제외하며 같은 방문자의 24시간 중복 제한은 유지한다.
- `ClickStore.snapshot()`: 작품 `id,name,description,url,owner,origin`과 `popular_ids/latest_ids`만 반환한다. 방문자 ID, 인증·신고, revision, 클릭 횟수는 공개 필드에 없다. 최근 7일 경계 밖 클릭을 인기 점수에서 제외하며 동점은 **최초 등록일 최신순**, 그다음 ID로 결정한다.
- [`catalog_search.js`](catalog_search.js): 공개 순서 ID를 기준으로 이름/소개 검색과 정렬 변경, 12개 단위 추가 목록을 로컬 브라우저에서 계산하는 독립 모듈.
- [`click_beacon.js`](click_beacon.js): 기존 `a[data-work-link]`의 클릭·Enter·가운데 버튼 활성화에 `sendBeacon` 또는 `fetch keepalive`를 시도하는 독립 비차단 모듈. `preventDefault`·`await`를 사용하거나 `href/target/rel`을 수정하지 않는다. Django `CsrfViewMiddleware`에 맞춰 `csrfmiddlewaretoken`을 본문에 추가한다. **렌더링된 CSRF 토큰을 제공하지 않으면 전송도 수행하지 않으며 링크는 그대로 열린다.** `sendBeacon`의 true는 큐 적재일 뿐 서버 수집 성공이 아니다.
- 롤업은 완료된 UTC 일자에 대해 동일 실행 결과를 갱신하여 중복 합산을 방지하며, 7일 원시 클릭/중복키와 365일 비식별 일별 집계 후보 정리 계약이 있다. 집계 완료가 누락된 원시 데이터는 삭제를 거부한다.

## 로컬 재실행

```powershell
& "$env:USERPROFILE\Documents\Codex\venvs\codygallery-sp01\Scripts\python.exe" -m pytest spikes/sp-11/tests -q --junitxml=spikes/sp-11/evidence/local-001/python-tests.xml
node --test --test-reporter=tap spikes/sp-11/tests/browser_contract.test.cjs
```

[검증 요약](evidence/local-001/summary.md) · [Python JUnit](evidence/local-001/python-tests.xml) · [Node TAP](evidence/local-001/node-tests.tap). 합성 카드 0/1/12/13/25/100/1000개에서 순위·페이지 중복/누락을 시험했다. 모의 정상/오프라인/타임아웃/예외 조건별 클릭 30건씩 120건의 JS 이벤트가 동기적으로 링크 동작을 차단하지 않는지 확인했다.

## P2 전에 남은 실제 검증

**SP-11-A 실제 브라우저에서 새 탭 100%·수집률 정상 95% 제안/휴면/OFF/timeout 조건의 HTTP 수신·시간 실측은 NOT_RUN**이다. Node 모의 전송 성공 수는 실제 수신 수가 아니며, 팝업과 외부 사이트 이동 성공 여부를 확인하지 않는다. 실제 Pages 공개 origin와 Django 관리 origin 사이의 SameSite 쿠키·CORS·CSRF 토큰 발행 경로·브라우저 지원과 봇/미리보기 판정은 TBD-03으로 남는다. 서버는 client `user_activation` 주장을 신뢰할 수 없으므로 악성 전송을 완전히 차단했다는 뜻이 아니다.

**SP-11-B/C/D 일부만 로컬 PASS.** 실제 PostgreSQL, 정적 발행/캐시 반영, 5/15/60분 주기별 지연·발행량, 클릭 데이터 1년의 실제 달력 기준·개인정보 삭제/복구 및 URL 변경의 과거 집계 처리(TBD-07), 키보드/스크린리더 사용성, 운영 무료 한도·부하 실측은 NOT_RUN. 공개 클릭 횟수는 표시하지 않으며 유효 클릭은 외부 사이트 방문 성공/전환이 아니다. 이 구현을 P2 공개 승인으로 해석하지 않는다.
