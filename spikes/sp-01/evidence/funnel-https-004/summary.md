# funnel-https-003/004 — HTTPS 정책 활성화와 실제 합성 Funnel 검증

- 날짜: 2026-11-30 KST, 관련 G-003/T-005, D-004.
- 테스트 대상은 **현재 개발용 Windows PC**의 합성 Django `/healthz/`·`/probe/`에 한정한다. 제품 로그인·등록·운영 데이터, AWS/Neon/Discord는 실험 대상에서 제외했다.
- 비밀 토큰, 실제 장치 FQDN, Tailnet 계정 식별자, 인증서 등은 Git 증거에 기록하지 않았다.

## 정책 및 사전 조건

1. 사용자가 Tailscale 콘솔 `Access controls > JSON editor`의 `Add Funnel to policy`를 눌렀다. 페이지를 새로고침한 뒤 `nodeAttrs`의 `target: ["autogroup:member"]` / `attr: ["funnel"]`이 **저장된 상태**임을 관찰했다. 이는 **모든 Tailnet 구성원에게 Funnel 사용 권한을 줄 수 있는 범위**이며 실험 후에도 계정에 남는 정책이다. 해당 설정 자체가 외부 서비스를 게시하는 것은 아니다.
2. [funnel-https-003 원시 결과](../funnel-https-003/result.json): Funnel 정책만 켜진 상태에서 로컬 합성 API 시작 PASS, 공개 명령에서 첫 활성화 안내가 계속되어 **BLOCKED**, 공개 HTTPS **NOT_RUN**, 공개 설정·리스너 정리 PASS. 이를 통해 정책과 별도로 HTTPS 활성화가 필요함을 조사했다.
3. 콘솔 `Network > DNS > HTTPS Certificates`에서 사용자가 HTTPS 활성화 안내를 확인하고 **Enable**을 완료했다. 이후 페이지의 버튼이 `Disable HTTPS...`로 바뀌었음을 직접 확인했다. 콘솔은 **향후 발급되는 장치 인증서의 장치명·Tailnet 이름이 삭제할 수 없는 공개 인증서 투명성(CT) 로그에 남을 수 있음**을 경고한다.

## 공개 HTTPS 실제 실행

- [funnel-https-004 원시 결과](result.json): `run_funnel_https.py`를 `--bg` 없이 실행. 기존 Funnel/Serve `{}`, `127.0.0.1:18889` 포트 미사용 확인 후 일회용 토큰을 프로세스 환경에서만 사용해 합성 프록시와 HTTPS Funnel 생성.
- **9/9 PASS**: 로컬 합성 응답, Funnel 구성 생성, 기본 시스템 CA 저장소 및 실제 `*.ts.net` 호스트명으로 TLS 검증된 `/healthz/` 200, 익명 403, 틀린 토큰 403, `/probe/` 200, 미허용 경로 404, POST 405, 합성 앱을 중단·재시작한 뒤 동일 HTTPS 주소에서 `/healthz/` 200 복귀.
- 공개 요청은 **해당 Windows 장치에서 자신의 공개 HTTPS 주소로 수행**했다. 외부의 독립 네트워크/기기로부터의 접속 성공 및 장기 속도·부하·인증서 갱신은 **NOT_RUN**이다.

## 종료 및 차단

- 실행 `finally`에서 Funnel 프로세스 종료와 `funnel reset` 시행, 로컬 합성 서버 종료. 원시 결과 `funnel_reset_ok`, `funnel_config_empty_after`, `serve_config_empty_after`, `loopback_listener_closed` 모두 **true**.
- 별도 CLI 상태 조회로 `funnel status --json`/`serve status --json` 모두 `{}`, TCP 18889 리스너 0 재확인.
- 종료 뒤 같은 Windows 장치에서 이전 HTTPS 주소로 별도 GET한 [원시 차단 검증](post_reset.json) 결과 **`ConnectionRefusedError`**. 외부 독립 클라이언트의 사후 접근 차단은 **NOT_RUN**.
- Tailnet 기기 연결은 유지 중. 개인 장치용 Funnel 정책과 DNS HTTPS 인증서 기능도 **의도적으로 그대로 유지**했고, 사용자 계정 정책을 실험 전 상태로 되돌렸다고 주장하지 않는다. 실제 API의 공개 설정과 로컬 테스트 리스너만 해제했다.

## 결론 및 남은 검증

도메인 구매 없이 Tailscale Funnel 합성 API에서 **실제 공개 HTTPS·TLS 호스트 검증·접근 제어·동일 주소에서 재시작 복귀·공개 해제**가 작동했다는 실측 증거를 확보했다. 그러나 정식 서비스 선택(D-004 **PROPOSED**) 및 T-005 **IN_PROGRESS**는 유지한다. 로컬로 옮길 **별도 보유 PC**에서의 FQDN/Discord OAuth 콜백 연속성, 부하·장애·원격 독립 네트워크 E2E, SP-04 긴급 차단, SP-05 CSRF/쿠키/Discord 인증, 운영 DB 백업·전환, AWS 제거 여부는 미검증이다. Render 자연 cold 10초 기준 FAIL도 이번 결과로 해소되지 않는다.
