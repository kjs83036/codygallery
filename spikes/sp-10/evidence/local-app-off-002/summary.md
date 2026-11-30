# SP-10 로컬 합성 Django 전체 앱 OFF·복구 002

- 실행일: 2026-12-01 KST
- 대상: `spikes/sp-01/app/manage.py`를 독립 `127.0.0.1` 임시 포트에서 기동한 **합성 Django 서버 프로세스**.
- [실행 스크립트](../../run_local_app_off_rehearsal.py), [최종 원시 결과](result.json), [초기 성공 증거](../local-app-off-001/result.json).
- 운영 AWS, Cloudflare, Neon, Discord, Tailscale 설정은 변경하지 않았다. `SP01_ENV`·`DATABASE_URL` 등 환경변수를 제거해 합성 로컬 서버와 기본 SQLite 설정만 사용했다.

## 실행 결과

- 첫 정상 Django `/healthz/`: HTTP 200 및 `{\"status\": \"ok\"}`, 바이트 SHA-256 결속.
- 실제 Django 프로세스 종료를 확인하고 HTTP 요청 두 번이 모두 연결 오류로 분류돼 **전체 로컬 Django 앱 OFF 감지 PASS**.
- 발생한 `backend_down` 첫 관찰은 알림 대상, 동일 장애 반복 관찰은 중복 억제.
- 동일 포트에서 Django를 재기동해 HTTP 200·동일 바이트 확인. 복구 처리 후 다시 종료했을 때 새 장애 알림 허용.
- 최종 **10/10 PASS**. 앞선 첫 실험도 **10/10 PASS**였으며 종료/오류의 정리 경로를 보강해 두 번째 실행으로 재확인했다. 실행 끝에 임시 서버 프로세스를 종료했다.
- [GitHub Actions run #46449317565](https://github.com/kjs83036/codygallery/actions/runs/46449317565)에서도 `격리 Django 전체 앱 OFF·복구 리허설` 단계와 필수 테스트·합성 후보 생성이 모두 success. 실제 `sp10-local-smoke-46449317565-1` 아티팩트(id `15393366887`, ZIP SHA-256 `cdd03a8ae4b2e0863abeb37125b202b43f27a872f99b9da19a2d79432e412236`)를 다운로드해 `sp10-ci-app-off/result.json` **10/10 PASS** 및 기존 `sp10-ci-rehearsal/result.json` **15/15 PASS**를 재확인했다.

## 남은 경계

- 이 실험의 `actual_local_django_app_shutdown=true`, `actual_full_cloud_app_shutdown=false`. AWS 호스트/컨테이너의 실제 전체 중단이나 독립 외부 관찰자, 네트워크 분리/타 지역 감지, 복구 지속성에 대한 증거로 확장하지 않는다.
- `AlertLedger`는 프로세스 메모리 내 합성 알림 상태이며 Discord 실제 전송은 **NOT_RUN**이다. 알림 성공·중복은 실제 메신저 전달을 의미하지 않는다.
