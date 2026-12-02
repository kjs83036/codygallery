# AWS 임시 백엔드 → 로컬 서버 이전 실행계획

- 기준일: 2026-11-30 KST. 관련 결정: [D-003](DECISIONS.md), 목표: [G-003 / T-004~006](PROJECT_MAP.md).
- 상태: T-004 **IN_PROGRESS**(승인된 EC2 합성 Docker 배포·SSH 터널 90회·재부팅 복귀 실측), T-005 **IN_PROGRESS**(현재 개발 PC의 합성 DB 백업·복원 첫 리허설 PASS), T-006 **PLANNED**. 이 문서는 실행·검증 계약이지 P1 서비스 공개나 로컬 전환 완료 증거가 아니다.
- 사용자 결정: 기존 AWS **6개월 Free Plan**을 단기 활용하고, 약 3개월 뒤 보유한 컴퓨터로 운영 백엔드를 이전한다. 공개 갤러리는 Cloudflare Pages 정적 제공을 유지한다.
- [D-011](DECISIONS.md) 확정: 현재 Windows **개발 PC는 미래 운영에 사용하지 않는다**. 이전 대상은 개발 PC가 아닌 **별도 보유 컴퓨터**이며, 현 개발 PC의 실험 PASS를 대상 장비의 준비 완료로 해석하지 않는다. 감시·백업·알림의 상시 실행도 개발 PC에 두지 않는다.
- 계정 콘솔 배포 전 읽기 전용 확인(2026-11-30): Free Plan 활성, **89일 잔여**, 비용 예산 1개/이상 탐지 모니터 1개 활성, **당시 서울 리전 EC2 인스턴스 없음**. 이후 승인된 1대 배포 및 17개 활성 리전 핵심 자산 조회는 aws-001·005를 참조한다. 크레딧 잔액·계정 번호·개인 식별 청구 상세는 공개 저장소에 기록하지 않는다.
- 날짜 기준: 89일은 관찰 시점의 표시이고 정확한 만료 시각은 최신 콘솔에서 다시 확인한다. 2027년 2월 하순 종료를 가정해 **최소 14일 전에 이전 완료**를 목표로 한다. 크레딧 소진 시 더 일찍 중단될 수 있다.
- 주의: AWS 크레딧의 별도 표시 만료일은 Free Plan 종료일이 아니다. Free Plan 종료 전 이전 및 검증을 우선한다.
- **2026-11-30 사전 검증:** AWS Global View 컴퓨팅/스토리지 0, 서울 `t3.micro` Free tier eligible·Linux $0.013/h 확인. 기존 월 $1 예산의 실제 비용 >$0.01 알림은 있으나 크레딧 소진 감시 및 발송 미검증. SP-01 Django pytest 6/6, 로컬 Docker 빌드/API smoke 3종 PASS. EC2 생성·01-F AWS API 실측 NOT_RUN. [증거](../spikes/sp-01/evidence/aws-preflight-001/summary.md)
- **2026-11-30 실제 배포:** EC2 1대·암호화 gp3 8GiB와 IPv4 1개 생성. 기존 AL2023 `curl-minimal` 패키지 충돌을 수정한 부트스트랩으로 합성 Docker 실행, SSH 터널 API **90/90 PASS**, 재부팅 후 Docker 자동 복귀 확인. 퍼블릭 API/Neon 연동·장시간 유휴와 실제 청구는 미검증. [증거](../spikes/sp-01/evidence/aws-001/summary.md)
- **2026-11-30 비용 후속:** Free Plan `FREE/ACTIVE`·잔액 USD 121.15·정확한 만료 2027-02-25 19:22 KST 조회. 기존 월 USD 1 비용 예산의 크레딧 포함 설정을 해제하여 월 USD 0.017 발생, 경보 `ALARM`, Gmail 실수신 확인. 개별 EC2/EBS/IPv4 청구와 크레딧 시계열 감소는 아직 미검증. [증거](../spikes/sp-01/evidence/aws-002/summary.md)
- **2026-11-30 후속 AWS-003:** 기존 EC2에서 30.22분 관찰 유휴 후 최초 응답 200, 신규 격리 Neon PostgreSQL17 `verify-full` TLS 60/60, 임시 제한 API HTTPS 세 실행 **180/180**과 무인증/잘못된 URL 차단 및 터널 정리 PASS. 성공 응답 최장 21.1초 한 건을 보존. **서비스별 청구 반영·정식 HTTPS 도메인·OAuth Origin은 미완료**. [증거](../spikes/sp-01/evidence/aws-003/summary.md)
- **2026-11-30 후속 AWS-004:** 격리 Neon 자동 휴면 중 첫 TLS 연결+조회 **1.087초**, 자기 PostgreSQL 세션 종료 후 **첫 재연결 0.490초** 및 10회 안정 연결 PASS. 기존 DB/데이터 무변경. AWS EC2 `running`, Free Plan 잔액 USD 121.15/예산 USD 0.017 유지; Cost Explorer `Estimated=true`여서 **실제 요금·크레딧 감소 확인은 계속 필요**. [증거](../spikes/sp-01/evidence/aws-004/summary.md)
- **2026-11-30 후속 AWS-005/006:** AWS Bills에서 EC2·IPv4·EBS 표시 사용량과 단가 합산 약 USD 0.01674가 예산 USD 0.017과 부합했고, 11월 예상 실제 결제액 **USD 0.00** 및 크레딧 적용 확인. 활성 17개 리전의 EC2/EBS/EIP/NAT는 서울 1대·디스크 1개 외 0; Redshift/GuardDuty 일부 API는 구독 필요로 조회 불가. 예산 자동 조치 0개. Cost Explorer 유료 프로그램 API 호출 금지, **확정 결산과 크레딧 차감 시계열만 대기**. [원인](../spikes/sp-01/evidence/aws-005/summary.md) · [후속](../spikes/sp-01/evidence/aws-006/summary.md)
- **2026-11-30 로컬 리허설:** 실제 이전 대상 장비 확인 이전에, 현재 Windows 개발 PC Docker의 별도 내부 네트워크에서 합성 PostgreSQL 3건을 백업·복원하고 해시를 대조했다. 소스 중지 후 복원 DB를 사용하는 Django 합성 API 3경로 HTTP 200 PASS. 호스트 포트 공개 없이 시험 후 새 컨테이너·네트워크 정리. [local-migrate-001](../spikes/sp-01/evidence/local-migrate-001/summary.md). 제품 DB·이미지·인증·단일 writer 이전은 미검증.

## 1. 배포 대상과 결정 경계

| 기능 | AWS 기간 후보 | 로컬 이전 후 후보 | 상태 |
|---|---|---|---|
| 공개 추천/수강생 갤러리 | Cloudflare Pages 정적 제공 | Cloudflare Pages 유지 | 유지 방향 합의, 긴급 제거 SP-04 미검증 |
| Django/HTMX 인증·등록·관리 | AWS EC2의 Docker 기반 서비스 | 보유 컴퓨터의 동일 Docker/Compose 앱 | **합성 Django 배포 PASS**, 실제 인증/운영 앱 및 로컬 이전 NOT_RUN |
| PostgreSQL | 기존 Neon Free **비파괴 연결 후보** | 로컬 PostgreSQL 또는 검증된 원격 DB | 이전 방식 및 원본 데이터 소유권 미확정 |
| 이미지·발행·예약 작업 | 이식 가능한 저장소·작업 구성 후보 | 로컬 파일/객체 저장 및 예약 실행 후보 | SP-02/03/08/09 검증 필요 |
| 외부 URL 확인 실행기 | 별도 네트워크/권한 격리 필수 | 로컬에서도 별도 격리 필수 | SP-07 PASS 전 공개 금지 |

Render는 기존 SP-01 실측의 비교·복귀 후보로 보존한다. Render 01-C 자연 cold p95 **12.704초 FAIL**은 AWS 채택으로 지워지지 않는다. EC2가 항상 실행될 수 있다는 공급자 특성만으로 서비스 응답 속도·비용을 PASS 처리하지 않는다.

## 2. T-004 — AWS EC2 제한된 기술 검증

1. **계정·비용 게이트:** Free Plan과 만료일/잔여 크레딧을 콘솔에서 재확인. 서울 및 AWS Global View의 EC2 리소스 집계는 확인했고, 구체 EBS/스냅샷/Elastic IP/NAT/로드밸런서 및 AWS 전체 서비스 자원·소모는 필요시 추가 조사한다. 실제 요금표로 EC2 인스턴스·CPU 크레딧·EBS·IPv4·전송·백업·로그의 상한 시나리오 계산. 적격 후보 `t3.micro`/ `t3.small` 중 우선 `t3.micro` 합성 실험을 비교하되, 메모리가 부족하면 측정 후 `t3.small`을 재평가한다. 신규 리소스 생성 전 비용·보안·권한 게이트 준수. 기존 월 $1 예산의 수신자 설정은 확인했지만 실제 발송/크레딧 잔액 경보는 미검증.
2. **합성 앱 배포:** 기존 SP-01 Django fixture를 Docker로만 시험. 최소 권한 IAM, IMDSv2, 좁은 보안 그룹, HTTPS/인증 경계, 보안 업데이트, 비밀값 비노출, 실행 중 비용 관찰. 인스턴스 종류는 계정/리전 가용성과 비용 증거를 보고 결정. 실제 Discord/학생 데이터 사용 금지.
3. **동일 조건 비교:** Pages는 유지하고 AWS API `/healthz/`, `/probe/`, `/readyz/`를 Render와 구분하여 일반 요청 최소 30회, 장시간 유휴 후 최초 요청, 서비스 재시작 및 DB 조회를 계측. 응답 p50/p95/max, HTTP 상태·타임아웃, 앱 자원·DB RTT·전송량·일 예상 비용 기록. AWS 자체의 절전이 없더라도 최초 요청 시간/장애는 실제 측정.
4. **결과 판정:** 공개면 2초, 유휴 중 방문 독립성, 기존 01-C 비교 목표, 무료 플랜 소진 위험을 함께 평가. Render와 비교한 AWS 결과는 새 01-F 후보 결과로 기록하며 기존 01-C FAIL과 구분. EC2 합성 배포 성공은 P1 운영 배포 성공이 아님.

## 3. T-005 — 로컬 이전 준비와 리허설

1. 남는 컴퓨터의 CPU/RAM, 디스크/SMART, OS, 실제 전력소비, 절전·자동 재시작, UPS/정전, 회선의 공인 IPv4/CGNAT·업로드 대역폭·변동 IP·약관 확인.
2. 개발·운영과 분리된 합성 Compose 스택에서 같은 이미지·코드 커밋·설정으로 Django, PostgreSQL 및 필요한 작업을 가동. DB와 이미지의 분리 백업→복원, 스키마 버전·정합성·비밀 교체, 파일 권한, 알림·작업 누락·재기동을 시험한다. 기존 Neon `codygallery`를 실험 대상으로 강제 장애·삭제·수정하지 않는다.
3. 실제 도메인 비용 0원 목표를 검증한다. 공개 `*.pages.dev`는 그대로 사용하되 관리 API에는 안정적인 **HTTPS 주소, Discord OAuth redirect URI, 쿠키/CSRF origin**이 필요하다. Cloudflare Tunnel의 정식 호스트명은 관리 가능한 도메인 소유 조건을 확인하고, 무료 DDNS·리버스 프록시·터널 후보는 포트 개방·CGNAT·약관·안전성까지 비교한다. 임시 Quick Tunnel을 정식 서비스 주소로 전제하지 않는다.
4. 외부 URL 격리는 네트워크·파일·자격 증명 차단을 실측한다. 로컬 호스트의 다른 개인 서비스와 격리하고, 최소 공개 포트/방화벽, 운영 접근, 패치·로그·백업 보안·외부 장애 감지를 검증한다.
5. **리허설:** 합성 데이터로 AWS/Neon 후보 → 로컬 PostgreSQL/이미지 복원 → 앱 실행 → 원자적 발행·긴급 제거·기존 Pages URL/캐시·Discord 콜백과 등록/수정/삭제 E2E를 확인. SP-03/04/05/07/09/10의 공개 필수 게이트를 생략하지 않는다.

## 4. T-006 — 실제 전환과 AWS 정리

- 기한: 콘솔 기준 실제 무료 플랜 종료 **14일 이상 전 이전 완료 목표**, 늦어도 무료 이용 종료 전에 모든 유료 위험 리소스의 정리 여부를 검증한다. 크레딧 부족·실패 시 더 일찍 중단/전환.
- 전환 직전 DB/이미지 일관 백업과 복원 검증, 안전 변경 기록/삭제 차단 목록 동기화, 정확한 서비스 버전과 공개 스냅샷 기록. 쓰기 경로를 한 곳으로 제한해 AWS/로컬 간 **동시 이중 쓰기 금지**.
- 최종 증분 반영 → 단일 DB/앱 writer 전환 → 새 HTTPS API 및 OAuth callback/세션/CSRF 확인 → Pages 열람·링크·등록·삭제·신고·관리·긴급 제거 실측. 전환 중 공개면은 검증된 안전본을 유지하거나 필요 시 점검 상태.
- 롤백: 안전 상태가 오래된 이전 DB로 무조건 되돌리지 않는다. 전환 후 새 쓰기가 있으면 역방향 데이터 복원·검증 없이 AWS로 전환 금지. 실패 시 공개 안전 유지/관리 변경 중지, 원인 해결 후 재시도.
- 이전 완료를 확인한 후에만 AWS 리소스의 정지·삭제 범위, 잔여 EBS/스냅샷·IPv4·기타 리전 리소스·월 청구 항목을 확인한다. 인스턴스 종료·데이터 삭제 같은 파괴적 조치는 별도 권한/승인 경계 준수.
- 완료 증거: 동일 코드·DB/이미지 복원 해시·실제 공개/인증/CRUD/삭제/백업·장애 감지 E2E, 신규 외부 HTTPS 주소, 비용·만료일/자원 정리 영수증. 미검증 항목은 BLOCKED/NOT_RUN으로 남긴다.

## 5. 실행 순서와 잔여 결론

| 순서 | 실행 | 선행 게이트 |
|---|---|---|
| 지금 | T-004 AWS EC2 합성 Docker 90회·재부팅 복구, 분리 Neon TLS/세션 단절·재연결 및 임시 HTTPS 검증 완료. 01-A/E 개별 표시 사용량·단가 대조 PASS, 최종 청구는 대기 | 기존 Neon 무변경 |
| 다음 | 월말 최종 청구·크레딧 차감이 반영되면 **Bills 무료 UI로만** 재조회. DB 전체 장애·복원은 전용 안전 시나리오 준비 후, 정식 HTTPS 도메인/Origin과 로컬 장비 조사를 이어 수행 | [aws-005](../spikes/sp-01/evidence/aws-005/summary.md) · [aws-006](../spikes/sp-01/evidence/aws-006/summary.md), 안정 공개/인증 게이트 선행 |
| P0 중 | SP-02/03/04/05/06/07/08/09/10 검증. T-005의 합성 PostgreSQL 백업·복원과 **컨테이너 교체 후 명시적 볼륨 복구 PASS**. 다음은 실제 이전 대상 하드웨어 확인, 고정 HTTPS·OAuth origin 및 DB/이미지/인증 전체 리허설 | [local-migrate-002](../spikes/sp-01/evidence/local-migrate-002/summary.md) · [D-004 HTTPS 후보](DECISIONS.md), 공개 안전 게이트 |
| 만료 전 | 실제 로컬 이전, T-006 검증 및 AWS 정리 | 공개/복구/인증/네트워크 PASS |
| 이후 | P1 공개 및 P2/P3 운영 개선 | 단계별 인수 테스트 |

**미확정:** AWS 11월 최종 청구·크레딧 변화·Cost Explorer API 별도 사용료 반영, 구독 제한이 있는 서비스 및 일부 미조사 AWS 리소스, 로컬 하드웨어와 공개 HTTPS 진입 경로, 로컬 DB 전환 시점, 월 운영비(전기·인터넷 포함 여부), 마이그레이션 중단 허용 시간. AWS `t3.micro` 선택·17개 활성 리전 핵심 자산 및 Free Plan 만료일은 검증되었다. 미확정 항목을 근거 확보 전 완료로 기재하지 않는다.

### T-005 외부 HTTPS 경로 검증 순서 (D-004)

1. 무료·도메인 무구매 후보는 **Tailscale Funnel `*.ts.net`**을 먼저 검토한다. Tailscale Personal의 계정/서비스 조건, 이름 변경과 데이터 전송 제한을 확인한다. 현재 Tailscale 1.104.7 설치·tailnet 기기 연결, 합성 API HTTPS·접근 제한·동일 URL의 로컬 프로세스 재시작·공개 해제 **PASS**. 단, **같은 Windows PC에서 접근한 실증**이며 별도 외부 네트워크 및 실제 이전할 컴퓨터에서의 FQDN·성능·운영 인증은 **NOT_RUN**이다. [루프백](../spikes/sp-01/evidence/funnel-local-002/summary.md) · [웹 승인 차단](../spikes/sp-01/evidence/funnel-https-002/summary.md) · [실제 TLS 9/9](../spikes/sp-01/evidence/funnel-https-004/summary.md).
2. HTTPS 고정 주소를 확보해도 **실제 Discord 인증·회원 데이터는 사용하지 않는다**. SP-05에서 쿠키 `Secure`·`SameSite`·Domain/Path·CSRF trusted origins·OAuth redirect URI 일치, 프록시 `X-Forwarded-Proto` 신뢰 범위와 Host 검증을 별도 실험한다. 신규 HTTPS 공개 전에 /healthz 같은 합성 경로 외 등록·관리 경로를 노출하지 않는다.
3. 대안은 소유 도메인 + Cloudflare Named Tunnel(연간 도메인 비용), 무료 DDNS + 직접 HTTPS(공인 IP/포트개방/CGNAT 확인 필요), Workers 기본 도메인 + 프록시(인증·비공개 오리진 연결 설계 필요) 순으로 비교한다. [근거와 재평가 조건](DECISIONS.md)은 D-004에 유지한다.
4. AWS→로컬 이전 때 공개 HTTPS 호스트가 달라지는 경우 Discord 앱 redirect URI·CSRF origin·쿠키·백업/롤백을 함께 변경해야 한다. **오리진·단일 writer 전환 전에** 합성 환경에서 콜백 연속성을 검증한다. 실제 보유 PC의 CPU/RAM/디스크/UPS/회선 정보 확인 전 T-005 완료 불가.

2026-11-30 T-005 중간 증거: [local-migrate-002](../spikes/sp-01/evidence/local-migrate-002/summary.md)에서 현재 개발 PC의 OS/메모리/디스크·전원·유선 링크를 관찰하고 Tailscale/Cloudflare 관련 원격 TCP 443 연결 3/3 PASS. 그러나 공유기 WAN/CGNAT와 실제 이전 예정 컴퓨터의 하드웨어는 미확인. 명시적 PostgreSQL 17 볼륨으로 합성 DB 대상 컨테이너를 삭제·재생성하고 데이터 SHA 일치·Django 3경로 HTTP 200 확인. 소유 볼륨/네트워크 정리 PASS. **Funnel은 beta·대역폭 제한, 장치별 `*.ts.net` DNS이므로 호스트 이름 연속성은 단순 보장되지 않는다.** 실제 로그인·관리 정책 변경·서비스 공개는 별도 시험 게이트에서 수행해야 한다.

2026-11-30 T-005 HTTPS 준비 [funnel-local-002](../spikes/sp-01/evidence/funnel-local-002/summary.md): Tailscale 설치 완료, `NeedsLogin` 확인. 합성 Django 전용 루프백 프록시의 토큰/Host/메서드/경로 거부 및 HTTP 정상 응답 **12/12 PASS**, 실제 DB 환경변수 차단, serve 모드 HTTP 200·정리 PASS. Tailscale 앱에서 사용자가 가입 약관 확인·본인 계정 로그인 후 정확한 노드 FQDN/기존 Funnel 상태를 먼저 확인한다. **외부 TLS 연결·Funnel 재시작/해제·오리진/CSRF/OAuth 검증은 NOT_RUN**. CLI를 `--bg`로 실행하면 재부팅 후에도 공개가 유지될 수 있으므로 첫 합성 실험은 명시적 종료·공개 해제·리슨 확인 게이트를 적용한다.

2026-11-30 [funnel-https-002](../spikes/sp-01/evidence/funnel-https-002/summary.md): 기기 로그인·고유 `*.ts.net` 확인 완료. 단, 첫 공개 CLI는 tailnet 웹 활성화 승인 전이어서 구성 생성이 실패/차단되며 외부 TLS 실측 전 단계에 머문다. [Funnel 공식 문서](https://tailscale.com/docs/features/tailscale-funnel)는 Windows Administrator 콘솔과 HTTPS 인증서 및 정책의 `funnel` 노드 속성을 요구한다. 기본 정책이 tailnet 전체 구성원으로 열릴 수 있으므로 사용자가 Access controls > Funnel의 승인 범위 확인 후 활성화한다. CLI 자동 정책 변경을 계정 승인 없이 우회하지 않는다. 두 차례 시도 후 Funnel/Serve `{}`·리스너 0 복원 확인.

2026-11-30 [funnel-https-004](../spikes/sp-01/evidence/funnel-https-004/summary.md): 사용자가 현 Tailscale 관리 화면에서 **Access controls > JSON editor**의 `funnel` 노드 속성(`autogroup:member`)을 적용, **Network > DNS > HTTPS Certificates**를 켠 뒤 `Disable HTTPS...` 표시로 반영 확인. `--bg` 없이 합성 API를 `*.ts.net` HTTPS로 단기간 공개하여 기본 TLS 검증·접근 제한·동일 URL 로컬 재시작 **9/9 PASS**, 종료 후 Funnel/Serve `{}`·리스너 0·동일 PC HTTPS 재요청 `ConnectionRefusedError` PASS. 이번 실제 실행에서 관리자 콘솔 승격은 **필요하지 않았음**(공식 문서 요구 가능성과 별도 관찰). **정책 범위는 일반 구성원 전체**, 계정 정책 및 HTTPS 활성화는 유지한다. DNS/장치명 인증서 CT 기록 공개 주의. 실제 이전할 PC의 DNS/OAuth redirect URI 고정 및 외부 독립망 E2E는 여전히 검증 필요.

2026-11-30 T-005 선행 로컬 안전 실험: [SP-05 origin-001](../spikes/sp-05/RESULT.md)에서 **가짜 OAuth state/Host·Origin/CSRF·Secure 쿠키·30분 유휴 세션 15/15 PASS**. [SP-02](../spikes/sp-02/RESULT.md) 격리 PG17 원자성 8/8, [SP-03](../spikes/sp-03/RESULT.md) 로컬 스냅샷 13/13, [SP-04](../spikes/sp-04/RESULT.md) 로컬 안전 차단 10/10, [SP-06](../spikes/sp-06/RESULT.md) 오프라인 URL 46/46, [SP-07](../spikes/sp-07/RESULT.md) Docker 내부망 canary 19/19도 선행 검증했다. **실제 이전 장치·독립 외부망·OAuth callback/FQDN 이동·Discord·CDN 긴급 제거·운영 DB/이미지·완전한 egress 격리 및 이전 E2E는 NOT_RUN**. 기존 Funnel 공개 설정은 해제된 상태다.
