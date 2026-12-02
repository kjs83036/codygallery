# 코디갤러리 — P0 기술 검증 실행 전략 및 실험 가이드

- 버전: 0.1 (실행 전략 기준선; 현재 진행 상태는 아래와 인계 문서 참조)
- 기준일: 2026-11-29
- 저장 위치: `docs/P0_EXECUTION_PLAN.md`
- 기준선: 기획 인터뷰 v1.1, 요구사항 v1.1, 심층 리서치, ARCHITECTURE.md v0.1, TECHNICAL_VALIDATION.md v0.1
- 현재 상태(2026-12-02): P0-00 DONE, **SP-01~12 IN_PROGRESS**. SP-11/12는 P2의 **로컬 합성 일부**만 새로 착수했고 운영·외부 격리/비용 기준은 NOT_RUN이다. SP-01의 Cloudflare Pages·Render Free·Neon Free·AWS/Tailscale 실측은 [`SP-01 RESULT`](../spikes/sp-01/RESULT.md), SP-02~12의 증거는 각 [`spikes/`](../spikes/) 결과를 따른다. 최신 우선순위는 [`NEXT_SESSION.md`](NEXT_SESSION.md).
- 이 파일은 실행 전략을 재구성한 Markdown이며 기존 기술 검증 계획서의 케이스·합격 기준을 대체하지 않는다. 최초 작성 시점의 공급자 정책과 실행 가정은 이후 [`spikes/sp-01/POLICIES.md`](../spikes/sp-01/POLICIES.md)에서 별도 검증했다.

## 1. 검토 결과 및 결정 경계

요구사항 재작성보다 기술 실험에 착수하는 것이 적절하다. 가장 큰 위험은 (1) 백엔드 휴면과 무관한 공개 열람, (2) 정적 공개 데이터의 긴급 제거, (3) 사용자 제출 URL의 안전한 외부 접속 격리다. 무료 호스팅 선택은 세 위험과 예약 작업, 복구까지 확인한 뒤 확정한다.

### 기존 합의 유지

- 누구나 추천/수강생 작품 열람, 확인창 없이 새 탭 직접 이동. 지정 Discord 서버 가입자만 등록·수정. 사전 승인 없음, 실제 공개 반영 후 완료 표시.
- Django+HTMX, 정적 공개면과 동적 관리면 분리, Docker 기반 이전, 공개 GitHub 및 MIT 라이선스. 월 0원과 무료 기본 도메인은 목표.
- 초기 화면 2초, 백엔드 시작 5~10초 정도 허용, 30~60초 지양. 긴급 숨김·삭제·차단은 일반 발행보다 우선.
- 일별 백업, 7일 보관, 월 1회 별도 복구 검증. 권한 검증, 개인정보 삭제, 외부 요청 격리, CI 필수.
- 확정 정책의 정확한 범위는 인터뷰 D01~D80 및 요구사항 81개를 우선한다.

### 잠정안

Django 5.2 LTS, Python 3.12, PostgreSQL, Tailwind(또는 단순 CSS), S3 호환 저장소, DB outbox 및 management command, 외부 스케줄러, 버전 스냅샷, 독립 공개 안전 제어, Playwright, pytest 등은 선택 후보이다. 버전 및 제공업체는 실험 후 ADR로 확정한다.

### 위험과 단순화

| 위험 | 대응 |
|---|---|
| 정적 배포와 즉시 삭제 충돌 | 이전 배포 URL·이미지 주소·캐시를 포함한 제거 경로 검증; 실패 시 독립 점검 전환 |
| 백엔드 휴면과 예약 실행 | durable outbox와 별도 트리거, 누락 감지 및 재시도 |
| Docker와 실제 격리의 차이 | 별도 실행기, 네트워크 차단·권한 부재를 실제 환경에서 검증 |
| 서로 다른 무료 도메인 | 관리 폼·세션을 Django origin에 유지하는 안과 단일 origin 프록시 비교 |
| 삭제와 과거 백업 복구 | 최신 안전 기록을 적용하기 전 공개 금지 |
| 무료 한도 소진 | 과금·중단·안전 제어 영향 검토; 한도 소진 시 우회 노출 금지 |

모듈러 모놀리스, Django Admin, 템플릿, DB 제약, 작은 작업 테이블, Compose, GitHub Actions를 우선한다. Redis/Celery, Kafka, Kubernetes, 별도 SPA, 다수의 마이크로서비스는 필요성이 증명되기 전 도입하지 않는다. 안전 기준 자체는 축소하지 않는다. 이미 전달된 화면이나 서비스 밖 복제본의 소급 회수는 보장할 수 없으므로 서비스 통제 경로를 명시한다.

## 2. 실행 로드맵

SP-01부터 시작하되 최종 호스팅 확정과 초기 비교를 분리한다. 실제 휴면을 기다리는 동안 로컬 SP-02/06/08 및 CI 준비를 수행한다.

2026-11-30 **D-003 전환 계획 추가**: 기존 Cloudflare Pages 공개면은 유지하고 AWS Free Plan의 EC2를 **새로운 임시 Django 백엔드 후보**로 우선 검증한다. 보유 컴퓨터로 무료 플랜 종료 전에 이전한다. 신규 EC2·도메인·DB·스토리지의 비용/보안/실제 응답은 아직 미검증이며, 자세한 실행·이전·롤백 계약은 [AWS→로컬 이전 실행계획](AWS_TO_LOCAL_PLAN.md)을 따른다. 기존 Render 01-C FAIL 및 SP-04 긴급 제거, SP-07 격리 등 필수 게이트는 삭제하거나 소급 완화하지 않는다.

```mermaid
flowchart TD
 G[안전하고 빠른 무료 운영] --> A[SP-01/02 비용과 이전]
 G --> B[SP-01/03 공개 성능]
 G --> C[SP-03/04 발행과 제거]
 G --> D[SP-05/09 인증과 개인정보]
 G --> E[SP-06/07 외부 요청 안전]
 G --> F[SP-02/08/09/10 지속 운영]
 A --> H[P0 필수 게이트]
 B --> H
 C --> H
 D --> H
 E --> H
 F --> H
 H --> I[비공개 MVP]
 I --> J[P1 공개 게이트]
 J --> K[P2 SP-11/12]
 K --> L[P3 상태 확인과 통계]
```

```mermaid
flowchart TD
 A[P0-00 저장소와 조건 동결] --> B[SP-01a 정책 조사]
 A --> C[SP-06a URL 정규화]
 A --> D[SP-02a 로컬 DB]
 A --> E[SP-08a 이미지]
 A --> F[SP-10a 최소 CI]
 B --> G[SP-01b 실측]
 B --> H[SP-07 격리 예비 검토]
 B --> I[SP-05 인증과 origin]
 B --> N[SP-02b 예약 실행]
 D --> N
 C --> J[SP-06b 접속 판정]
 H --> K[SP-07 실제 격리]
 K --> J
 D --> L[SP-03 발행]
 G --> L
 L --> M[SP-04 긴급 제거]
 E --> M
 I --> O[SP-09 복구]
 M --> O
 N --> O
 O --> P[SP-10b 배포와 롤백]
 M --> P
 F --> P
 P --> Q[SP-01c 전체 구성 재판정]
 K --> Q
 J --> Q
 G --> Q
 Q --> R{필수 게이트 충족?}
 R -->|예| S[ADR과 비공개 MVP]
 R -->|아니오| T[대안 실험]
 T --> B
```

| 실험 | 우선순위 | 난이도 | 능동 작업량 추정 | 시점 | 상태 |
|---|---|---|---|---|---|
| P0-00 | 최우선 | 하 | 2~4h | P0 | DONE |
| SP-01 | 최우선 | 중 | 4~8h | P0 | IN_PROGRESS |
| SP-02 | 높음 | 중 | 4~8h | P0 | IN_PROGRESS (격리 PG17 8/8·outbox 연계 28/28 일부) |
| SP-03 | 최우선 | 중상 | 5~10h | P0 | IN_PROGRESS (PG17 outbox→로컬 HTTP 28/28·공유 로컬 프로세스 경합 회귀 26/26) |
| SP-04 | 최우선 | 상 | 6~12h | P0 | IN_PROGRESS (로컬 HTTP 경합 11/11, 실제 전용 Pages V1/V2·구 deployment/preview 제거·강화·Edge 검증 PASS; 타 PoP·정확한 제거 시간·원격 경합 미완료) |
| SP-05 | 높음 | 중상 | 5~10h | P0 | IN_PROGRESS (합성 Origin 15/15, 로컬 HTTPS/Edge OAuth state·Origin/CSRF·세션 18/18; 실제 Discord 앱/가입 NOT_RUN) |
| SP-06 | 높음 | 중 | 3~6h | P0 | IN_PROGRESS (오프라인 URL 46/46) |
| SP-07 | 최우선 | 상 | 6~16h | P0 | IN_PROGRESS (AWS 직접 DNS·안전 redirect 28/28, 제어 DNS rebind·취소 26/26 일부, 로컬 자원 10/10·IPv4/IPv6·합성 DB 내부망 26/26·절대 HTTPS 302/사설 DNS 목적지 12/12; AWS 동일 자원 BLOCKED·공인 DNS/타 VPC 미검증) |
| SP-08 | 보통 | 중 | 2~5h(축소) | P0/P1 | IN_PROGRESS (합성 이미지 12/12·Python 3.12/Pillow 12.3 12/12·Edge 14/14 PASS, 4/3/1열·16:9 및 이미지 크기/CPU 계측; 실제 서버·스토리지·CDN 복구·광범위 접근성 NOT_RUN) |
| SP-09 | 높음 | 상 | 5~10h | P0 | IN_PROGRESS (실제 합성 PG17 대용량 청크 암호화·복원 2회 각 13/13, 복구키 재래핑 19/19, Docker 읽기 역할 분리 8/8, AEAD 소형 묶음 14/14, checkpoint/경계 29/29 및 Windows 일회용 예약 복원 PASS; 실제 오프호스트 전송/복원 BLOCKED_TOOL_SAFETY, 영구 키·외부 ACL·DB/이미지 전체 원자 백업·지속 자동화/실 복구 NOT_RUN) |
| SP-10 | 높음 | 중 | 3~6h(축소) | P0/P1 | IN_PROGRESS (보호된 `main` CI #46464784447 필수 두 작업 PASS, 사용자 승인형 Pages 실제 배포 #46464992801 성공 및 canonical·신규 고유 URL **20/20 바이트 일치**. 기존 고유 URL **18/18 접근 지속**. 기존 rollback 30/30·합성 schema migration/rollback 13/13·알림 13/13 PASS. provider 직접 Pages Write 우회 기술 실험 **FAIL**·관리자 예외 `ACCEPTED_RISK`([D-009](DECISIONS.md), 완전 차단은 `NOT_REQUIRED`), 안전 원장/제품 migration·실전 Discord 전달 미완료) |
| SP-11 | 보통 | 중 | 4~8h | P2 전 | IN_PROGRESS (로컬 수집·정렬·브라우저 전송 후보) |
| SP-12 | 보통 | 상 | 6~12h | P2 전 | IN_PROGRESS (로컬 격리 브라우저·주기·이미지 후보) |

작업량은 계획 가정이며 실제 경과 시간이나 완료 약속이 아니다. 휴면·일별 작업·보관 관찰 및 재실험 시간은 별도이다. SP-08/10의 전체 제품 검증은 P1 전, SP-11/12는 P2 전, 주기 접속 검사와 고도화 통계는 P3 전 수행한다.

### 2.1 AWS Free Plan 만료 전 로컬 이전 병행 트랙

| 작업/목표 | 진행 시점 | 완료 조건 | 현재 상태 |
|---|---|---|---|
| T-004 AWS 계정·비용/자원 게이트 및 합성 EC2 성능 비교 | 즉시, SP-01과 병행 | 기존 자원·크레딧/비용 상한·보안 확인 후 동일 fixture로 30회 이상 API 계측 및 Render 비교 | IN_PROGRESS (일부 콘솔 읽기 전용 점검 완료) |
| T-005 로컬 하드웨어·HTTPS 도메인·Docker/DB/이미지 이전 리허설 | P0 중, 만료 전 충분한 여유 확보 | 안전한 외부 접속, DB/이미지 복원, OAuth/CSRF, 발행·긴급 삭제·격리·알림 E2E | IN_PROGRESS (개발 PC 합성 DB 복원·Funnel HTTPS·Origin 모형 부분 PASS; 별도 이전 PC 미확인) |
| T-006 최종 이전·복귀/정리 | AWS 무료 플랜 종료 최소 14일 전 완료 목표 | 단일 writer 전환, 공개/관리/복구 검증, 과금 위험 AWS 자원 목록·정리 증거 | PLANNED |

AWS Billing에서 2026-11-30 Free Plan 잔여 **89일**을 확인했고 서울 리전 EC2 인스턴스는 없었다. 실제 종료 시각은 콘솔에서 다시 확인한다. **크레딧 자체 만료일과 Free Plan 종료일을 혼동하지 않는다.** 다른 리전 자원, EC2 사양·사용료, 보유 컴퓨터의 인터넷 접근 방식은 아직 미확정이다. 계정 ID·크레딧 잔액·비밀값은 공개 저장소에 남기지 않는다. 비용·운영 위험이 남으면 EC2 생성/배포를 보류하고 실행 가능한 대안을 기록한다.

## 3. 공통 환경·판정 규약

Git, Python, Docker/Compose, PostgreSQL, Django, Gunicorn, pytest/pytest-django, httpx, Playwright Chromium(필요 시 WebKit), Pillow 후보. 하나의 합성 앱과 fixture를 공유한다. 호스팅·Discord·백업·격리 계정 및 권한은 해당 실험 직전에 확인하고 결제나 권한 변경은 별도 승인한다.

실험별 README에 코드 커밋, 이미지 digest, 환경·리전·상품·정책 확인일, fixture, 네트워크, 측정 조건과 합격 기준을 먼저 동결한다. 일반/warm 30회, 실제 cold 10회 이상, 제거 조건별 5회 이상은 제안값이다. 실패/timeout을 버리지 않고 n, 성공/실패, p50/p95/max(예: nearest-rank), 단위를 기록한다. 실제 휴면과 재시작, mock과 실제 API, 단위 테스트와 실제 배포를 구분한다.

- PASS: 모든 필수 기준에 해당 환경의 실제 증거 존재.
- FAIL: 실행했으나 기준 미충족.
- NOT_RUN: 아직 미실행.
- BLOCKED: 실행에 필요한 권한·환경·의존성 부족.

안전 실패는 평균 성능이나 비용 절감으로 상쇄할 수 없다. 외부 네트워크 실험은 소유·허용된 fixture 및 canary에 한정한다. 실제 제3자 내부망이나 클라우드 metadata를 시험하지 않는다. 비밀·실제 학생 데이터는 사용하거나 공개하지 않는다.

## 4. 실험별 실행 계획

각 절의 케이스는 기존 TECHNICAL_VALIDATION.md의 상세 케이스와 함께 사용한다. 아래 추가 조건은 제안이며 기존 케이스를 삭제하거나 합격 기준을 소급 변경하지 않는다.

### SP-01 — 무료 호스팅·휴면·성능

목적/가설: 정적 공개면이 Django/DB 휴면과 독립적으로 빠르게 제공되고 전체 무료 조합이 가능하다. NFR-01~04, OPS-05, TBD-01/02/09. 후보 및 실행 세부 사항은 §5 참조. 동일 정적 페이지, Django probe, DB 최소 조회, 계측 스크립트 작성. 정책·성능·휴면·OFF·DB 장애·비용·한도 초과 및 이용 조건 검증. 공개 p95 LCP/첫 카드/링크 활성 각각 2초, cold p95 10초 이하 제안. 30~60초 반복은 보류. 증거: 정책 URL, CSV, trace, 휴면 로그, 비용표. 실패 시 공급자·발행 방식 변경 또는 승인된 로컬 이전. ADR: 호스팅/도메인/비용. SP-01a/b는 예비 결론, SP-01c에서 SP-02/03/04/05/07/09/10의 결과를 반영해 최종 판정.

D-003에 따라 **01-F AWS EC2 상시 실행 후보 비교**를 새로 추가한다. 기존 Cloudflare Pages·Render·Neon 실험을 대체하지 않고 AWS Free Plan 적격·비용·기존 자원 확인 후 합성 API의 warm/유휴 이후 최초 요청, Neon DB 연결, 서버 재시작, CPU/RAM·전송량을 측정한다. AWS 비휴면은 Render 자연 cold FAIL을 무효화하지 않으며 EC2 운영 자체는 비용·권한 검증 후 별도로 진행한다. 세부 작업은 [AWS→로컬 이전 실행계획](AWS_TO_LOCAL_PLAN.md).

### SP-02 — DB·작업·이식성

목적/가설: PostgreSQL 트랜잭션과 DB outbox + management command + 승인된 예약 실행으로 상시 브로커 없이 운영 가능. WRK-05, PUB-03, NFR-04, OPS-01~05, TBD-01/09.

최소 코드: `models.py`, `jobs.py`, `scheduler_probe.py`, PostgreSQL Compose, concurrency/transaction/recovery 테스트. Work(정규화 키, revision), PublicationJob(목표 revision, 상태, lease, 재시도), JobExecution(시작·종료·결과).

| 케이스 | 절차/기준 |
|---|---|
| 02-A | 동일 키 동시 20건 중 한 건 성공; rollback 시 작품과 outbox 모두 미생성; URL 변경 경합 안전 |
| 02-B | 실행기 2개, 중간 종료, lease 만료, 동일 job 재실행; 유실·중복 부작용·버전 후퇴 0 |
| 02-C | 실제 휴면 중 예약 실행, 누락 후 보충; 가상 주기와 실제 일별 이력 구분 |
| 02-D | backoff, 알림 실패·폭주, 전체 앱 OFF 외부 감지 |
| 02-E | 새 Compose에서 설정 변경만으로 정상/오류 smoke 및 복원 연계 |

측정/증거: 작업 지연, DB 연결, CPU/RAM, 재시도, 제약·트랜잭션 assertion, 예약 이력. 실패 시 claim/트랜잭션/스케줄러 변경, 필요 시 별도 큐 비교. ADR: DB/작업/이전. 실제 예약과 동시성·이식성 확인 후 종료. 백업은 SP-09.

### SP-03 — 정적 발행과 일관성

목적/가설: DB commit과 outbox를 묶고 완전한 스냅샷을 원자적으로 활성화하여 공개 완료 오표시를 방지. PUB-01~03/06, WRK-06/08/10, GAL-01/02/07, TBD-02/08/10. 후보: 전체 HTML, HTML+JSON, 비공개 객체+활성 포인터.

최소 코드: `generate_snapshot.py`, `publisher.py`, `verify_publication.py`, 템플릿, 합성 DB. 절차: 변경+작업 기록 → 공개 허용 필드 추출 → 생성/검증 → 비공개 업로드 → 최신 버전 조건부 활성화 → 실제 URL 확인.

| 케이스 | 절차/기준 |
|---|---|
| 03-A | 등록·수정·추천·URL/이미지 변경·삭제; 실제 목표 공개 확인 전 완료 금지 |
| 03-B | 단계별 실패/rollback/중복 요청; 부분본 없이 마지막 안전본 유지 |
| 03-C | v1 지연 후 v2 활성화, v1 재개·동시 실행; 실제 포인터 후퇴 0 |
| 03-D | 숨김 수정, 관리자 재공개; 숨김 유지와 최신 내용 확인 |
| 03-E | 비공개 ID/통계/비밀 sentinel; HTML/JSON/sitemap/이미지/오류 누출 0 |
| 03-F | 25/100/1000 규모, 정상 30회 이상; p95 15초, max 60초 제안 |
| 추가 제안 | 확인 직전 다른 수정·삭제, 목표 상태 대체와 완료 구분 |

측정: commit/생성/업로드/활성화/공개 확인 시간. 증거: 체크섬, 공개 응답, 경합 로그, CSV. 실패 시 발행 단위·CAS/직렬화 변경. ADR: 공개 계약, 버전, 발행 시간. 로컬+클라우드 검증 후 SP-04에 동일 프로토타입 전달.

### SP-04 — 긴급 제거·캐시

목적/가설: 일반 발행 실패 중에도 서비스 통제 경로의 삭제·숨김·차단을 보장하고 낡은 발행·롤백의 재노출을 막는다. PUB-04/05, WRK-09/11, MOD-04/06, AUTH-06, OPS-06, TBD-02/10. 후보: 재배포+purge, 독립 제어, 전체 점검 전환(최초 실험 추천).

최소 코드: SP-03 재사용, `safety_state.py`, `emergency_block.py`, `verify_routes.py`, `route_inventory.json`. 실제 공개·이전 배포·직접 이미지/객체·sitemap·catalog URL을 기록하고 캐시를 형성한 뒤 일반 발행을 중지, 긴급 차단, 기존/새 브라우저로 재검사, 낡은 작업과 롤백 재개를 수행한다.

정상 삭제, 발행기 장애, 오래된 URL, 캐시, 안전 제어 실패, 계정 일괄 삭제·URL 차단, 직접 이미지 URL, 무료 한도 오류를 검증한다. 실제 한도 고의 소진 대신 오류 주입과 공식 정책 대조. 합격: 제거 확인 후 재노출·완료 오표시·안전 상태 후퇴 0건; 제거 max 60초는 승인 전 잠정 제안. 조건별 5회 이상, 삭제 접수/차단/DB 반영/제거 확인/공개 재개 시각 기록. 증거: 경로 목록, 헤더, 실제 응답, 롤백 로그. 실패 시 비공개 객체+통제 경로 또는 후보 탈락. ADR: 제거·캐시·운영 런북. 모든 통제 경로 입증 전 공개 불가.

### SP-05 — Discord 인증·권한·세션

목적/가설: 본인 인증과 가입 자격을 분리해 탈퇴자의 삭제권과 등록 제한을 양립. AUTH-01~07, MOD-01/02/06, STA-01, SEC-01, TBD-03/06/07. 후보: 공식 OAuth2 `identify` 및 최소 가입 조회 scope, 동일/분리 origin. 실제 테스트 앱·서버·테스트 계정 필요. `discord_auth.py`, `permissions.py`, `session_policy.py`, `anonymous_cookie.py`, mock fixture.

- 정상 OAuth, 취소, state 오류, callback 재사용, token 만료/폐기 후 재인증.
- 실제 가입/비가입/탈퇴 및 mock 429/5xx/timeout. 등록·수정 시 재확인 실패는 차단.
- 타인 작품 접근, 관리자 직접 호출, 제한 계정, 계정 삭제 및 세션 무효화.
- 29분대/30분 유휴 경계, 자동 폴링 미연장, 브라우저 종료 세션 복원 한계.
- origin 간 로그인 복귀·CSRF·팝업/모바일; 익명 쿠키 7일, 신고 24시간 중복 제한 및 동시 요청.

기준: 권한 우회, 토큰 노출, 이메일 수집, 중복 신고 0건. 측정: 사람 승인 제외 인증 시간, 조회 결과, 세션 경계. 증거: 마스킹 설정/로그, 실제 브라우저, 권한표, 테스트. 실패 시 공식 인증 흐름/origin 변경. 탈퇴·제한·관리자 권한은 TBD-06/07/10 정책 확정 후 검증. ADR: 인증·세션·origin. mock만으로 종료 불가.

### SP-06 — URL 정규화·판정

목적/가설: 의미 있는 경로·쿼리를 유지하며 중복·차단을 일관되게 판정. WRK-04/05/08/11, SEC-03, TBD-04/10. 입력 URL, 실제 이동 URL, 정규화 키를 분리. 표준 파서 후보, `normalize_url.py`, `classify_response.py`, `fixtures/url_cases.csv`, 단위 테스트.

루트 슬래시, 호스트 대소문자, 서로 다른 경로/경로 대소문자, 기능 쿼리, 추적 쿼리, HTTP/HTTPS, 해시 라우팅, 모호한 URL, 중복·차단, 로그인 필요 페이지, TLS/404/401/403/429/timeout/redirect 판정표 작성. HTTP/HTTPS 동일성 등은 TBD로 유지한다. 네트워크 없는 정규화 시험 먼저, 실제 접속은 SP-07 환경에서 수행. 정규화 키를 이동 URL로 무조건 사용하지 않는다.

기준: 확정 판정표 100%, 중복·차단 우회 0, 다른 의미 보존, 실패 후 기존 상태 유지. 측정/증거: 판정 CSV, 허용률, 접속 시간, 동시성 테스트. 실패 시 파서/정규화/모호한 입력 정책 변경. ADR: URL 동일성과 접속 판정. 실제 격리 판정은 SP-07과 별개.

### SP-07 — 외부 요청 격리

목적/가설: 별도 검사기가 운영 DB·비밀·내부망에 접근할 수 없는 실제 경계 확보. SEC-03/04, WRK-04, TBD-05. 후보: 별도 VM, 제한 네트워크 컨테이너, 강제 egress 통제 경계. 일반 Docker만으로 합격 불가.

최소 코드: `checker/Dockerfile`, `checker/check_url.py`, Compose, 통제된 public fixture/private canary/DNS fixture, 테스트. 허용 HTTP(S), 금지 주소 범주, 통제된 DNS 변경·redirect, 운영 자격증명/호스트 소켓/파일 권한 부재, 과대 응답·지연·동시성·종료, 실제 배포 후보에서 재시험, 설정 변경 회귀를 검증한다. 실제 제3자 대상 시험 금지.

잠정 상한: connect 3초/total 10초/5 hops/1MiB/동시 2. 측정: 실제 연결·canary 수신·자원·종료. 기준: 금지 연결과 권한 노출 0, 정상 fixture 성공, 상한 준수. 증거: 정책 설정, canary·네트워크 로그, 자원 및 권한 결과. 실패 시 제공업체/경계 변경 또는 승인된 로컬 격리. ADR: 배치·권한·자원. 실제 운영 후보에서 PASS 전 P1 공개 금지.

### SP-08 — 이미지 및 UI (P0 축소)

목적/가설: 제한된 자원으로 안전한 5MB 이미지 처리와 정적 카드 제공 가능. IMG-01/02, SEC-02/05/08, UI-02/03/04/06, TBD-08. Pillow, 기본 CSS/Tailwind, `process_image.py`, 합성 이미지, `sample_cards.html`, 테스트.

정상 JPG/PNG/WebP, 5MB 경계, 위조·손상·과대 픽셀, 교체/삭제/기본 이미지, 텍스트 escaping 및 안전 링크, 4/3/1열·16:9·긴 텍스트·테마·키보드·포커스·빈 상태. 후보 16MP, 640x360/960x540, WebP 품질 70/85. 5MB 바이트 정의 확정 필요. 기준: 위험 파일/스크립트 실행/삭제 이미지 재노출 0, 허용 이미지 정상. 측정: 크기·화질·CPU/RAM·전송량, 브라우저 화면과 접근성 결과. 실패 시 픽셀/해상도/라이브러리 변경. ADR: 이미지 처리·저장. P0는 기술 위험과 대표 카드, P1에서 전체 UI/업로드 검증.

### SP-09 — 백업·복구·삭제 보존

목적/가설: DB와 이미지 일별 분리 백업 및 최신 안전 기록으로 과거 백업 복원 후에도 삭제·숨김·차단 유지. OPS-02/03/04/06, AUTH-06, PUB-04, NFR-04, TBD-07/09. PostgreSQL pg_dump/pg_restore, 비공개 객체 저장소, checksum manifest. `backup.py`, `restore.py`, `verify_manifest.py`, `reconcile_safety_state.py`.

합성 데이터 생성→백업→작품 숨김/삭제/계정 삭제/URL 차단→별도 환경 복원→최신 안전 상태 적용→새 공개 세대 생성→노출 검사. 분리 권한·7일 보관·백업 누락, 이미지 참조, 안전 기록 손상/유실, 백업 중 변경, 복구 후 보관기간 정리(클릭 7일, 오류 14일, 완료 신고 90일, 감사/일별 집계 1년 등 실제 기준선 확인)를 시험. 가상 시계와 실제 기간을 구분.

기준: 불완전한 복구는 공개 금지, 삭제/개인정보 재노출 0; 일반 RPO 24h/RTO 60분은 제안, 안전 변경 유실 금지. 측정: 백업 용량/시간, 복구 가능 시점, 소요 시간, 일관성·무결성. 증거: manifest, 복원 로그, 전후 assertion, 런북. 실패 시 정합성/저장소/안전 기록 방식 변경. ADR: 복구와 데이터 생명주기. TBD-07 정책 승인 전 최종 정책 검증 불가.

### SP-10 — CI·배포·롤백 (P0 축소)

목적/가설: 테스트된 정확한 커밋만 배포하고 최신 안전 상태가 유지되는 복구 가능. D80, SEC-06/07, OPS-01/06/08, PUB-04, TBD-09. GitHub Actions, Docker build, Dependabot, 공급자 API, 테스트 알림. P0-00에서 최소 CI 구성.

CI 성공/실패 및 미실행 필수 검사 배포 차단, tested commit/build digest/deployed commit 일치, HTTPS·Django `check --deploy`·비밀 설정, 실제 smoke, 호환 불가 DB rollback 차단, 안전 상태 유지, 외부 장애 감지 및 알림 실패·중복, 공급자 자동 배포의 CI 우회 여부. 측정: CI/build/deploy/복구 시간, 알림 지연. 증거: run ID, digest, 배포·smoke·롤백 로그. 실패 시 자동 배포 제한, CI 뒤 명시적 배포, 점검 후 전진 수정. ADR: 배포·롤백. P0 합성 앱과 P1 실제 서비스 판정 분리.

**[D-011](DECISIONS.md) 운영 경계:** 개발 PC는 운영 감시·알림·백업의 실행 주체가 아니다. 예약 미발화는 `NOT_OBSERVED`로 두고 서버 측 무료 감시의 실제 발화/알림·원장·한도를 검증한다. 개발 PC 상시 예약 우회책은 사용하지 않고, 로컬 실험은 일회용 실행 후 정리한다.

### SP-11 — 클릭·정렬·검색 (P2 전)

목적/가설: 직접 링크 이동을 방해하지 않는 익명 집계와 정적 검색·인기순 가능. STA-01~06, GAL-04~06, TBD-03/07/09. `sendBeacon`/`fetch keepalive`, PostgreSQL 집계, 정적 catalog, `click_collector.py`, `aggregate_clicks.py`, `catalog_search.js`.

정상/휴면/OFF/timeout 각 30회 이상 이동, 24시간 중복 경계/동시성, 7일 경계·쿠키 만료·URL revision 변경, 봇/preview, 0/1/12/13/25/100/1000개 검색·정렬·12개 추가 로딩, 7일 클릭/1년 집계 보관. 기준: 직접 이동 100%, 중복·누락·공개 클릭 수 누출 0, IP/지문 미사용; 정상 수집률 95% 제안, 휴면 손실 허용 TBD. 측정/증거: 이동 지연, 수집률 분모/분자, 순위 지연, 자원, 이벤트/DB assertion. 실패 시 수집 경로·갱신 주기 변경 또는 P2 보류. ADR: 집계 및 손실 정책. 외부 방문/전환 성공으로 해석하지 않는다.

### SP-12 — 자동 캡처 격리·비용 (P2 전)

목적/가설: 안전한 브라우저 캡처와 7일 자동/24시간 수동 갱신의 무료 운영 가능성. IMG-01/03~05, SEC-04, TBD-05/08. Playwright Chromium, 별도 격리 실행기, `capture.py`, Dockerfile, fixture.

SP-07을 문서·하위 리소스·iframe·redirect까지 확장, 자원/timeout/종료, 업로드 우선, 갱신 경계/동시 요청, 실패 시 기존/기본 이미지, URL 변경·삭제 뒤 늦은 작업, 규모별 비용 및 P1 검사 자원 보호. 기준: 금지 연결·낡은 덮어쓰기·재노출 0, 빈도 정책 준수. 20초/동시 1은 후보. 증거: 하위 요청·canary 로그, 자원·이미지·revision 결과. 실패 시 격리/자원 변경 또는 캡처 보류. ADR: 캡처 비용·환경. SP-07 성공을 캡처 PASS로 대체하지 않는다.

P3: 예약·격리 구조를 재검증하고 24시간 주기, 연속 2회 실패 표시, 회복 시 해제, 직접 이동 유지, 관리자 통계 권한·비식별화 및 비용 확인.

## 5. SP-01 상세 실행 가이드

### 5.1 공식 정책 확인 및 후보 압축 (SP-01a)

아래 수치는 앞선 답변에서 제시된 비교값으로, 실제 실행 전 공식 문서 및 계정 콘솔에서 재확인해야 한다. 정책 조사와 실측은 별개로 판정한다. 공식 링크가 있다는 사실만으로 현재 정책이 검증되었다고 처리하지 않는다.

| 후보 | 이전 답변의 비교 가정 (재확인 필수) | 공식 확인 경로 |
|---|---|---|
| Render Free | 15분 유휴, 시작 약 1분, 750시간/월, 512MB, 임시 디스크, 무료 DB 30일 만료; Docker 지원 | https://render.com/docs/free |
| AWS EC2 (D-003 신규 후보) | 현재 사용자 6개월 Free Plan, 잔여 89일(2026-11-30 확인); EC2 인스턴스 적격/상시 비용·EBS/IPv4·egress 및 다른 리전 자원 별도 확인 필요 | https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html ; https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html |
| Render Static | 원자적 배포·캐시 갱신; 전송/빌드 한도 공유 여부 | https://render.com/docs/static-sites |
| Koyeb Free | 60분 유휴, 일반 deep sleep VM 기동 1~5초(앱/DB 전체 아님), 0.1 vCPU/512MB, 리전 제한; 가입/카드/플랜 과금 위험 | https://www.koyeb.com/docs/run-and-scale/scale-to-zero ; https://www.koyeb.com/pricing |
| Neon Free | 100 CU-hours/월, 1GB/프로젝트, 5분 휴면, 전송/복구 제한 | https://neon.com/docs/introduction/plans |
| Cloudflare Pages | 정적 요청, 월 500 Git 빌드 가정; Direct Upload 별도 한도, 이전 고유 배포 URL | https://developers.cloudflare.com/pages/platform/limits/ ; https://developers.cloudflare.com/pages/configuration/preview-deployments/ |
| Workers + Static Assets | 무료 Worker 일 10만 요청 가정, Worker 우선 경로와 정적 fallback 동작 확인 | https://developers.cloudflare.com/workers/platform/pricing/ ; https://developers.cloudflare.com/workers/static-assets/ |
| R2 | Standard 10GB-month, Class A 100만/Class B 1000만, egress 무료 가정; 초과 과금 및 private bucket | https://developers.cloudflare.com/r2/pricing/ ; https://developers.cloudflare.com/r2/data-access/public-buckets/ |
| Backblaze B2 | 최초 10GB 무료 가정, 다운로드/거래/한도 및 분리 백업 | https://www.backblaze.com/cloud-storage/pricing |
| GitHub Pages | 정적 비교용, 운영 데이터 공개 금지, 이용 제한 | https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits |
| GitHub Actions | 공개 저장소 표준 runner 및 예약 지연/비활동 중단/사용 약관 확인 | https://docs.github.com/en/actions ; https://docs.github.com/en/actions/using-workflows/events-that-trigger-workflows#schedule |
| Cloudflare Cron | 가벼운 실행 트리거 후보, CPU/요청 한도 확인 | https://developers.cloudflare.com/workers/configuration/cron-triggers/ ; https://developers.cloudflare.com/workers/platform/limits/ |

후보별로 공식 URL, 확인일, 상품·계정 유형, 지역, 결제수단·가입 청구·자동 과금·hard cap 여부, 한도 리셋, Docker/포트/RAM/CPU, 디스크 지속성, 무료 DB 만료, 기본 주소, 외부 PostgreSQL, 객체 저장소, 전송, 예약 실행, 격리 및 공개 서비스 허용 조건을 기록한다. 불명확한 조건은 BLOCKED/보류로 분리한다. 계정 및 결제 절차는 승인 없이 진행하지 않는다. Koyeb 가입의 카드 사전 승인 및 유료 플랜 전환 가능성을 확인하고, Render 시작 지연은 실제 정상 응답까지 비교한다.

### 5.2 비교 구성

- A: Cloudflare Pages + Render/Koyeb Django + Neon PostgreSQL. 순수 정적 비교 기준. 배포마다 전체 공개본을 바꾸는 방식과 이전 주소 제거 위험을 확인한다.
- B: Cloudflare Worker를 공개 진입/안전 제어로, 비공개 R2를 정적 HTML·이미지 저장으로 사용 + Django + Neon. Worker 우선 경로, 활성 포인터 조건부 갱신, 캐시, 한도 초과 시 fail-closed를 검증한다. 공급자 종속성과 별도 코드 부담을 기록한다.
- C: 로컬 Docker/Compose + PostgreSQL + 파일/객체 adapter + 실제 격리 실행기. 이전 실험과 클라우드 실패 대안. 전력·인터넷·가동률·HTTPS 비용/운영 부담을 포함한다.

```mermaid
flowchart LR
 V[방문자] --> W[Worker 안전 제어 후보]
 W --> R[비공개 정적 객체]
 W --> D[Django 관리면]
 D --> N[(PostgreSQL)]
 D --> X[격리 실행기]
 X --> U[허용 외부 URL]
 D --> P[발행 작업]
 P --> R
```

예약 실행은 DB outbox의 지속성 및 별도 트리거를 비교한다. 요청 종료 후 메모리 작업 지속을 전제하지 않는다. GitHub Actions를 상시 서버나 휴면 우회에 사용하지 않는다. Cron의 CPU 제한 때문에 전체 Django 백업 실행기로 가정하지 않는다. Render/Koyeb 무료 격리 기능은 실제 증거가 없으므로 SP-07에 넘긴다. 같은 Docker 호스트라는 사실만으로 egress 격리가 성립하지 않는다.

### 5.3 최소 앱 구조 (SP-01b)

```text
spikes/sp-01/
  README.md
  Dockerfile
  requirements.txt
  app/manage.py
  app/config/{settings,urls,views,wsgi}.py
  public/index.html
  public/gallery/index.html
  public/style.css
  public/images/
  scripts/generate_fixtures.py
  scripts/measure_http.py
  scripts/measure_browser.py
  scripts/summarize.py
  tests/
  evidence/
```

합성 작품 25개 기준, 100/1000개 확장. 모든 후보에서 동일 HTML·CSS·이미지 바이트 및 초기 표시량 사용. PC 4열/태블릿 3열/모바일 1열, 16:9 카드, 직접 링크. 실제 학생 데이터 및 실제 서비스 회원가입은 제외한다.

Django 최소 endpoint: `/healthz/` DB 없는 응답, `/readyz/` SELECT 1 및 Server-Timing, `/probe/` 실제 정상 HTML marker. 응답 Cache-Control: no-store. 민감 오류는 반환하지 않는다. 예시 코드(미실행):

```python
from time import perf_counter
from django.db import connection
from django.http import HttpResponse, JsonResponse


def health(request):
    response = JsonResponse({"status": "ok"})
    response["Cache-Control"] = "no-store"
    return response


def readiness(request):
    start = perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        response = JsonResponse({"status": "unavailable"}, status=503)
    else:
        response = JsonResponse({"status": "ready"})
    response["Server-Timing"] = f"db;dur={(perf_counter()-start)*1000:.2f}"
    response["Cache-Control"] = "no-store"
    return response


def probe(request):
    response = HttpResponse('<main id="probe">Django probe</main>')
    response["Cache-Control"] = "no-store"
    return response
```

Docker 초안(실행 전 Python 패치 버전·digest·의존성 고정 및 URL 설정 필요):

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home appuser
COPY --chown=appuser:appuser app/ .
USER appuser
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 1"]
```

### 5.4 HTTP 측정 스크립트 초안

다음은 `/probe/` 전용 예시이며 실제 실행 전 자동 테스트 및 다른 endpoint의 marker 옵션을 보완한다. 헤더 수신 시간을 TTFB의 근사치로 기록하고, 정확한 최초 바이트 계측은 별도 curl/브라우저 timing을 병행한다. 실패는 개별 행으로 보존하고 성공 응답 지연과 실패율을 함께 보고한다.

```python
import argparse
import csv
import math
import time
from datetime import datetime, timezone
from pathlib import Path
import httpx

p = argparse.ArgumentParser()
p.add_argument('url')
p.add_argument('--count', type=int, default=30)
p.add_argument('--interval', type=float, default=2)
p.add_argument('--label', required=True)
p.add_argument('--output', required=True)
p.add_argument('--marker', default='id="probe"')
a = p.parse_args()
if a.count < 1 or a.interval < 0:
    p.error('count >= 1, interval >= 0 required')
path = Path(a.output)
path.parent.mkdir(parents=True, exist_ok=True)
header = not path.exists() or path.stat().st_size == 0
fields = ['timestamp', 'label', 'sample', 'status', 'headers_ms',
          'duration_ms', 'outcome', 'server_timing']
rows = []
with path.open('a', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    if header:
        writer.writeheader()
    for i in range(a.count):
        started = datetime.now(timezone.utc).isoformat()
        start = time.perf_counter()
        status = headers_ms = None
        timing = ''
        outcome = 'error'
        try:
            with httpx.Client(timeout=120, follow_redirects=False) as client:
                with client.stream('GET', a.url) as r:
                    headers_ms = (time.perf_counter()-start)*1000
                    status = r.status_code
                    timing = r.headers.get('Server-Timing', '')
                    body = r.read()
                    outcome = ('ok' if status == 200 and a.marker.encode() in body
                               else 'unexpected_response')
        except httpx.TimeoutException:
            outcome = 'timeout'
        except httpx.HTTPError:
            outcome = 'http_error'
        row = dict(timestamp=started, label=a.label, sample=i+1, status=status,
                   headers_ms=headers_ms, duration_ms=round((time.perf_counter()-start)*1000,2),
                   outcome=outcome, server_timing=timing)
        rows.append(row)
        writer.writerow(row)
        f.flush()
        if i+1 < a.count:
            time.sleep(a.interval)
ok = sorted(r['duration_ms'] for r in rows if r['outcome']=='ok')
print('samples:',len(rows),'success:',len(ok),'failed:',len(rows)-len(ok))
if ok:
    print('p95_success_ms:',ok[math.ceil(len(ok)*.95)-1],'max_success_ms:',max(ok))
```

```bash
python scripts/measure_http.py "$BACKEND_URL/probe/" --count 30 --interval 2 --label warm --output evidence/warm.csv
python scripts/measure_http.py "$BACKEND_URL/probe/" --count 1 --label cold --output evidence/cold.csv
```

cold는 실제 휴면 확인 후 한 번만 실행한다. 연속 30건을 cold 표본 30개로 간주하지 않는다. 제공업체 로딩 화면의 HTTP 200을 Django 성공으로 간주하지 않는다. 전체 timeout 상한과 리다이렉트/로딩 페이지 종료 조건은 실행 전 고정한다.

### 5.5 브라우저 측정 초안

```python
import asyncio
import json
import sys
from time import perf_counter
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={'width':390,'height':844},
                                        service_workers='block')
        page = await ctx.new_page()
        await page.add_init_script('''
          window.__lcp = null;
          new PerformanceObserver(list => {
            for (const e of list.getEntries()) window.__lcp = e.startTime;
          }).observe({type:'largest-contentful-paint', buffered:true});
        ''')
        start = perf_counter()
        await page.goto(sys.argv[1], wait_until='domcontentloaded', timeout=120000)
        await page.locator('[data-work-card]').first.wait_for(state='visible')
        card_ms = (perf_counter()-start)*1000
        await page.locator('[data-work-link]').first.click(trial=True)
        link_ms = (perf_counter()-start)*1000
        await page.wait_for_load_state('load')
        await page.wait_for_timeout(2000)
        print(json.dumps({'first_card_ms':card_ms, 'link_actionable_ms':link_ms,
                          'lcp_ms':await page.evaluate('window.__lcp')}))
        await browser.close()

asyncio.run(main())
```

실행 전 실패 행·trace·CSV, PC/모바일 네트워크 프로필, cold/warm 컨텍스트 재사용, 실제 새 탭 이동 검증을 추가한다. trial=True는 클릭 가능성만 검증한다. LCP 관찰 종료 기준과 탐색 timing을 고정한다. 위 코드는 실행되지 않은 초안이다.

### 5.6 반복 측정

| 조건 | 반복 제안 |
|---|---:|
| 로컬 기준 | 10 |
| PC/모바일 × 브라우저 캐시 cold/warm | 조합당 30 |
| Django warm | endpoint당 30 |
| 실제 Django 휴면 | 후보당 10 이상 |
| Django와 DB 동시 휴면 | 10 이상 |
| 백엔드 OFF·공개 열람 | 대표 조건당 5 |
| 발행·제거 예비 | 대표 조건당 5 |

예비 3회 후 본측정. 유휴 시작 → 상태 확인(휴면을 깨우지 않는 공급자 증거) → 첫 요청 → 정상 본문 확인 → 후속 warm → CSV·로그 기록. 모니터링/상태 요청이 휴면을 방해하지 않도록 한다. 위치, 네트워크, 브라우저, 리전, 캐시, 앱/DB 상태를 기록한다. 공개 화면 2초는 TTFB가 아니라 LCP·카드·링크 활성으로 판단한다.

### 5.7 무료 사용량 산정

| 가정 | 소규모 | 중간 | 확장 |
|---|---:|---:|---:|
| 일간 방문 브라우저 | 50 | 200 | 1000 |
| 작품 | 25 | 100 | 1000 |
| 일간 변경 | 5 | 20 | 100 |
| 월 변경 (30일) | 150 | 600 | 3000 |

- 월 전송 GB = 일 방문 × 방문당 페이지 × 실제 페이지 전송 KB × 30 / 1,000,000.
- 이미지 MB = 이미지 수 × 평균 KB / 1000. 백업·과거본·정리 전 데이터 포함 별도 계산.
- 일 Worker 요청 = 일 방문 × 페이지 수 × Worker 경유 요청 수 + 관리/봇/작업 요청.
- 월 DB CU-h = 평균 CU × 하루 활성 시간 × 30. 실제 autoscaling 및 여러 compute 별도 반영.
- 월 발행량 = 일 변경 × 30 × 변경당 배포/API 호출. Git 빌드와 Direct Upload 제한을 구분.
- 외부 검사·예약 실행·DB 전송·저장소 Class A/B·백업·캐시·봇·경보 여유를 추가한다.

예시 중간 가정(방문 200, 페이지 2, 500KB, Worker 14회, 변경 20): 월 전송 6GB, 월 발행 600회, 일 Worker 요청 5600회(부가 요청 제외). 이미지 100개 × 100KB = 10MB. DB 0.25 CU × 8h × 30 = 60 CU-h. 모두 추정이며 무료 정책 재확인 및 실제 계측 필요. 70/90% 경보는 잠정 제안.

### 5.8 채택/보류 및 SP-01c

필수 안전·권한·비용 조건을 통과한 후보끼리 성능과 편의성을 비교한다. 공개 p95 2초, cold p95 10초는 사전 동결할 제안 기준. 30~60초 반복, 예상치 못한 청구, 안전 제거 불가, 예약 불가, 격리 불가/입증 불가, 이전 곤란, 이용 조건 충돌은 보류/탈락 사유이다.

초기 후보: Pages(정적 기준), Worker+private R2(제어 경로), Render(비교 기준, cold 위험), Koyeb(가입·비용 확인 후), Neon(DB 우선 후보), B2(분리 백업). Render 30일 만료 무료 DB는 장기 운영 후보에서 제외하는 방향을 재확인한다. 외부 격리 환경은 미선정. SP-01a/b의 예비 결과와 SP-01c 전체 구성 결과를 별도로 기록한다. 실제 배포·실측 및 관련 필수 실험 없이 SP-01 전체 PASS 금지.

## 6. 저장소와 증거 관리

P0 시작 전 GitHub 저장소를 초기화하는 안을 추천한다. 실제 생성은 미수행. 공개 저장소/MIT 합의를 유지하되 실제 사용자 데이터 및 비밀은 제외한다. 기존 파일명은 확인 후 유지하고 불필요한 이름 변경은 피한다.

```text
codigallery/
  README.md
  LICENSE
  AGENTS.md
  .gitignore
  .env.example
  compose.yaml
  docs/
    INTERVIEW.md
    REQUIREMENTS.md
    RESEARCH.md
    ARCHITECTURE.md
    TECHNICAL_VALIDATION.md
    P0_EXECUTION_PLAN.md
    GOALS.md
    adr/
    runbooks/
  spikes/
    common/
    sp-01/
      README.md
      RESULT.md
      app/
      scripts/
      tests/
      fixtures/
      evidence/<run-id>/
        summary.md
        environment.json
        measurements.csv
        test-results.xml
  .github/workflows/ci.yml
  .github/dependabot.yml
```

처음부터 모든 경로/제품 모듈을 만들지 않고 필요한 만큼 추가한다. Docker는 Django/DB/격리 실행기의 환경 재현에 집중한다. 정적 파일과 계측기는 로컬로 충분할 수 있다. 공통 fixture 및 도구만 공유하고 실험 전용 인증·데이터·설정이 제품 빌드에 유입되지 않도록 한다.

### README 및 결과 양식

```markdown
# SP-XX
- 목적/가설 및 관련 요구사항/TBD:
- 사전 조건, 환경/권한, 합성 fixture:
- 고정한 합격 기준(기준선/제안):
- 실행 명령과 순서:
- 정상/실패/경계 케이스와 기대 결과:
- commit/digest/환경/정책 확인일:
- 실제 결과 및 원시 증거:
- 측정 n/성공/실패/p50/p95/max:
- 케이스별 상태: PASS | FAIL | NOT_RUN | BLOCKED
- 전체 판정, 미실행/차단 사유:
- 대안, ADR 후보, 재검증 조건:
- 후속 실험:
```

CSV: `run_id,case_id,environment,condition,started_at_utc,duration_ms,http_status,outcome,notes`. 민감 trace, OAuth 토큰, 실제 학생 정보, 원시 운영 백업, 쿠키/헤더는 비공개 보관하고 공개 Git에 마스킹 요약만 둔다. `.env.example`에는 이름과 안전한 예시만 사용한다.

제품 재사용: URL 정규화·이미지 처리·발행기·동시성 테스트·측정 스크립트는 요구 적합성, 보안, 유지보수성 및 회귀 검증 후 선택적으로 재사용. 가짜 인증·canary·합성 데이터·임시 설정은 테스트 전용.

### ADR

중대한 결정만 기록하며 실험마다 반드시 ADR을 만들지는 않는다. 후보: 호스팅/도메인, DB/작업, 발행, 긴급 제거, 인증/origin, URL 정책, 격리, 이미지, 복구, 배포. 연관 결정은 합칠 수 있다.

```markdown
# ADR-XXX — 결정 제목
- 상태: Proposed
- 관련 요구사항/TBD 및 증거 경로:
## 배경
## 대안과 장단점
## 결정 및 이유
## 결과와 제약
## 재검토 조건
```

실험 종료마다 `spikes/sp-xx/RESULT.md` 및 증거를 추가하고, `GOALS.md`와 `TECHNICAL_VALIDATION.md`의 상태를 갱신한다. 중요 결정 확정 시 ADR, 설계 변경 시 `ARCHITECTURE.md`, 실행 순서·방법 변경 시 이 문서를 갱신한다. 기존 사용자 정책 변경은 별도 승인과 요구사항 이력 갱신이 필요하다.

## 7. TBD 및 의사결정

| TBD | 내용 | 해결 실험 |
|---|---|---|
| 01 | 무료 구성·DB·스토리지·도메인·이전 | 01/02/09 |
| 02 | 일반 발행·긴급 제거·캐시·시간 | 03/04 |
| 03 | 신고/클릭 식별·손실 | 05/11 |
| 04 | URL 동일성 및 접속 판정 | 06/07 |
| 05 | 외부 요청/캡처 격리 | 07/12 |
| 06 | 탈퇴·제한·관리자 권한 | 05 |
| 07 | 개인정보 생명주기·삭제·복구 | 05/09/11 |
| 08 | UI/이미지 세부 규격 | 03/08/12 |
| 09 | 운영 시간·한도·복구 | 01/02/03/04/09/10/11 |
| 10 | 추천·차단·중복·관리 권한 | 03/04/05/06 |

정확한 TBD 정의는 요구사항 명세서를 우선한다. 사용자 정책 판단 후보: 탈퇴자 본인 인증 후 삭제 허용, 제한 계정 수정 제한 및 자기 삭제권 유지, 관리자 지정 ID 독립 여부, 삭제 후 제한 우회 방지를 위한 최소 정보 보존 근거/기간, 숨김 추천 복원 수동, 기존 공개 URL 차단 범위, 차단 해제 후 수동 재공개, 외부 추천과 수강생 URL 중복. 모두 검토안이며 승인된 정책이 아니다. 일반 발행 p95 15초/max 60초, 긴급 제거 max 60초, RPO 24h/RTO 60분, URL 검사 상한 및 무료 경보 수치도 제안이다.

## 8. P0 종료 게이트

- [ ] 무료 정책·비용·계정 권한 및 실제 측정 확인
- [ ] Django 휴면/OFF·DB 장애와 공개 열람 독립성 입증
- [ ] DB 동시성·예약·재시도·이식성 확인
- [ ] 정적 발행 원자성·실제 반영·최신성 검증
- [ ] 긴급 제거·이전 주소·캐시·롤백 및 재노출 방지 검증
- [ ] 실제 Discord OAuth/가입 재확인·권한·세션·신고 쿠키 검증
- [ ] URL 판정과 실제 환경 외부 요청 격리 PASS
- [ ] 이미지 처리·대표 카드 P0 기술 위험 확인
- [ ] 별도 백업 복원 및 최신 안전 상태 보존
- [ ] 최소 CI/배포/롤백/장애 감지 검증
- [ ] 필수 기술 TBD·ADR 및 사용자 정책 미결 사항 정리
- [ ] SP-08/10의 P1 잔여 케이스 및 P2/P3 후속 실험 기록

필수 안전 가정의 FAIL/NOT_RUN/BLOCKED를 방치한 채 최종 설계 확정/공개하지 않는다. 비공개 합성 실험은 가능하다. P0 종료와 P1 전체 인수 테스트·실제 공개 승인을 구분한다. P0-00은 완료했지만 P0 종료 게이트는 아직 미완료다.

## 9. 다음 대화 전달용 실행 요청

새 대화에서는 저장소 루트 `AGENTS.md`와 [`NEXT_SESSION.md`](NEXT_SESSION.md)를 먼저 읽고 Git HEAD와 미완료 작업을 재확인한다. SP-01 01-D의 실제 DB 장애 실험 가능 범위를 확인하고, 01-E 비용·한도 잔여 근거를 수집한다. Render 자연 cold 10회의 01-C 실패 판정과 Neon 복귀 5회 기록을 유지한다. 세부 실행 기준과 새로운 결과는 `spikes/sp-01/RESULT.md` 및 evidence에 남기고 관련 목표 상태와 결정 기록을 갱신한다. P0 완료 또는 실제 제품 공개는 별도 검증을 요구한다.

D-003 이후에는 [AWS→로컬 이전 실행계획](AWS_TO_LOCAL_PLAN.md)을 함께 읽고 T-004 계정·비용 게이트/EC2 후보 평가와 T-005 로컬 인프라·도메인 조사를 병행한다. AWS 무료 플랜 만료 전 전환이 별도 필수 일정이며, 이번 계획 변경을 EC2 생성·서비스 배포 승인이나 완료로 취급하지 않는다.

## 10. 현재 한계

이 문서는 당시 실행 전략을 정리한 기준선이다. 이후 공식 정책·일부 계정 요금 화면·실제 클라우드 배포와 성능은 SP-01의 정책·배포 게이트·증거 문서에서 별도로 확인했다. 격리·긴급 제거·복구 및 남은 비용 검증은 아직 끝나지 않았다. 추가 순서, 작업량, 기준 수치, 후보 및 디렉터리 구조는 제안으로 유지하며 기존 사용자 합의 및 원본 요구사항을 변경하지 않는다.
