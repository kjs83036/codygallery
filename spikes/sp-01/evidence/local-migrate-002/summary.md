# local-migrate-002 — 이전 대상 사전 점검과 PostgreSQL 볼륨 재생성 복구

- 날짜: 2026-11-30 KST. 관련: G-003/T-005, D-004.
- 이번 실행은 **현재 Windows 개발 PC**에서 수행했다. 2027년에 실제로 이전할 보유 컴퓨터는 아직 연결·관찰되지 않았으므로 결과를 그 컴퓨터의 적합성으로 일반화하지 않는다.
- 사용한 합성 API·DB 이미지는 [result.json](result.json)의 이미지 ID를 기준으로 한다. 실제 Neon `codygallery`·별도 Neon·AWS EC2 및 실제 학생 데이터는 변경하지 않았다.

## 1. 로컬 장비·네트워크 읽기 전용 사전 점검

| 점검 | 관찰 | 범위와 남은 조건 |
|---|---|---|
| OS·프로세서 | Windows 10 Pro, Ryzen 7 1700 (8코어, 16논리 스레드) | **개발 PC만** 확인 |
| 메모리 | 31.9 GiB 상당 | 실제 운영 장비 미확인 |
| 로컬 디스크 | 총 465.2 GiB, 여유 129.6 GiB 상당; `Get-PhysicalDisk`에서 SSD 2개 모두 `Healthy` | 장기 SMART 마모도·백업 독립성·복구 가능 여유공간 미검증 |
| 유선 네트워크 | 실제 Realtek NIC 협상 속도 1 Gbps | WAN 업로드 실측 아님. Hyper-V 가상 인터페이스 속도는 제외 |
| 기본 게이트웨이 | 사설 IPv4 범주 | 회선의 공유기 WAN 주소·CGNAT 여부는 **판정 불가** |
| 전원 | 균형 조정 전원 구성, S3 절전·최대 절전 지원; AC 전원 자동 절전 대기 **0초(비활성)** | BIOS 정전 복귀·UPS·전원 재인가 실증 필요 |
| Docker | 설치·기동 상태, PostgreSQL 17 및 합성 앱 이미지 사용 가능 | 실제 대상 OS·Docker 환경 미확정 |
| Tailscale | 서비스 및 CLI 미설치 | 실제 Funnel 인증·공개 시험 **BLOCKED_ENV** |
| 외부 443/TCP | `login.tailscale.com`, `controlplane.tailscale.com`, `cloudflare.com` 각각 연결 **3/3 PASS** | 원격 서비스 로그인·Funnel Relay 연결 및 TLS E2E 실증과 다름 |

개인 IP·계정·호스트 이름·MAC·라우터 관리자 인증은 수집 또는 Git 기록하지 않았다. 인터넷 ISP의 업로드, CGNAT, Wake-on-LAN, SMART, UPS 및 보유할 예비 PC는 직접 확인이 필요하다.

## 2. 데이터 볼륨 재생성 리허설

1. 기존 `rehearse_local_restore.py`가 PostgreSQL 17 이미지의 익명 볼륨을 자동 생성하는 문제를 확인했다. `local-migrate-001` 실행 시각(UTC 05:55)에 생성된 미사용 익명 볼륨 **정확히 2개**를 검증하고 해당 2개만 제거했다. 다른 Docker 볼륨·컨테이너는 변경하지 않았다.
2. 스크립트는 고유 실행 ID의 **명시적 이름 지정 PostgreSQL 볼륨** 두 개를 생성하고, `--internal` 네트워크와 호스트 포트 0개 조건을 유지하도록 고쳤다. 실행 완료 후 스크립트 소유 볼륨을 제거하도록 했다.
3. 새 소스 DB에 합성 3건 생성 → `pg_dump -Fc` 백업 **1,674B** → 새 대상 DB에 복원 → 행 3/3와 원본 SHA-256 일치.
4. **복원 대상 DB 컨테이너 삭제·동일 볼륨으로 새 컨테이너 재생성** → 행 3/3와 SHA-256 재일치 **PASS**. 소스 DB를 중지하고 복원 대상 DB를 사용하는 Django `/healthz/`·`/probe/`·`/readyz/` 각각 **200 PASS**.
5. 종료 후 `docker volume ls --filter dangling=true` **0건**, `label=codygallery.spike=local-restore` **0건**, `cg-restore-*` 네트워크 **0건** 확인. 기존 개발 환경의 다른 Docker 자원은 유지했다.

**검증:** Python 구문 검사 PASS, `spikes/sp-01/tests/test_spike.py` 기존 6/6 PASS, `git diff --check` PASS. [원시 결과](result.json)에는 실행 UTC, 이미지 ID, 행 해시, HTTP 상태 및 복원 후 재생성 증거를 보관한다.

## 3. 무구매 고정 HTTPS 경로 검토

- [Tailscale 공식 Funnel](https://tailscale.com/docs/features/tailscale-funnel): 모든 플랜에서 사용 가능하지만 **현재 beta**, MagicDNS·HTTPS·Funnel 허용 정책·로그인이 필요하며 정해진 포트(443, 8443, 10000)와 비설정식 대역폭 제한이 존재한다.
- [Tailscale Machine names](https://tailscale.com/docs/concepts/machine-names): `*.ts.net` DNS 앞부분은 해당 **장치 이름**에 연결된다. AWS 노드와 로컬 노드는 고유 이름을 가져야 하므로 주소를 자동으로 동일하게 유지한다고 가정할 수 없다. Discord OAuth 콜백 변경 또는 별도의 안정적인 진입점 검증이 필수다.
- [Cloudflare Tunnel 공식 설정](https://developers.cloudflare.com/tunnel/get-started/): 고정 공개 애플리케이션 경로는 Cloudflare에 등록된 **소유 도메인**이 선행되어야 한다. 임시 Quick Tunnel은 정식 고정 주소 대안이 아니다.

**판정:** 현재 개발 PC의 연결 조건과 **합성 백업·컨테이너 교체 후 데이터 지속성 PASS**. 실제 사용 예정 로컬 PC, ISP WAN/CGNAT, Funnel 계정 승인·설치·외부 HTTPS, 인증·쿠키·CSRF, 서버 정전/전원 자동복귀, 실제 DB·이미지의 검증은 **NOT_RUN/BLOCKED_ENV**. T-005와 G-003 **IN_PROGRESS**, T-006 **PLANNED** 유지.
