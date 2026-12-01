# limits-local-003 — 현재 소스의 Docker 자원 상한 재현

- 실행: 2026-12-02 KST, Windows 개발 PC의 Linux Docker Desktop, 기존 `python:3.12-alpine` 이미지. 실험 시작 전 Git HEAD `44f887e6080ab2f9a48e76476031849c2f65914f`. [원시 결과](result.json).
- 격리: `--network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 96m --pids-limit 32 --user 10001:10001`, 소스 read-only mount, 컨테이너 `--rm`; 자신의 127.0.0.1 HTTP fixture만 접속. 실제 URL·DB·AWS/metadata·계정 변경 없음.
- 결과 **10/10 PASS**: root 미사용·Docker socket 부재·루트 파일 쓰기 거부·정상 응답, 실제 응답 헤더와 스트림 각각 1MiB 초과 거부, 느린 스트림 deadline 거부, 총 10초 초과 후 거부 판정, 동시 2개 처리·3번째 거부·슬롯 회복. 종료 코드 0, 결과 JSON 파싱 및 개수 교차 확인.
- **한계:** 개발 PC Docker에서의 재현이다. 시간 초과 시 별도 작업 프로세스를 강제 종료하는 정책까지 증명하지 않으며, 실제 AWS에서 **10초/1MiB/동시성 동일 실행은 BLOCKED** 상태다. 전체 SP-07 및 운영 URL 검사 공개는 `IN_PROGRESS`/`BLOCKED` 유지.
