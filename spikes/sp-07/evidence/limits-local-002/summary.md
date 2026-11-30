# limits-local-001/002 — 소유 루프백 HTTP의 자원 한도 실측

- 2026-11-30 KST, 개발 PC **Linux Docker Desktop**에서 --network none, --read-only, --cap-drop ALL, no-new-privileges, 메모리 96MiB, PID 32개 제한으로 일회용 컨테이너를 실행했다. 자체 루프백 HTTP 외 외부 URL이나 AWS/VPC 메타데이터에는 접근하지 않았다.
- 첫 실행은 기본 python:3.12-alpine 이미지의 실행 UID가 root여서 **9/10 FAIL**(비root 검증만 실패). 비root UID 10001:10001을 지정한 후 [limits-local-001](../limits-local-001/result.json) **10/10 PASS**. 첫 실패의 출력은 도구에만 있고 파일로 저장하지 않아 원시 증거를 가장하지 않는다. 001의 JSON scope 문구는 당시 AWS 용도의 스크립트 이름이어서 실제 실행 장소가 AWS라는 뜻은 아니다.
- scope 문자열을 범용 Linux Docker로 바로잡고 비root 조건에서 재실행한 [최종 결과](result.json): **10/10 PASS**. 실제 루프백 소형 HTTP 응답 성공, 1MiB 초과 Content-Length/본문 스트림 각각 거부, 느린 실제 HTTP 스트림의 마감시간 위반 거부, Linux 실제 시계로 **총 10초** 초과 요청 거부, ThreadPool에서 동시 **2개만 허용·3번째 거부·완료 후 슬롯 재사용**. Docker socket 비마운트와 읽기 전용/비root도 확인했다.
- **AWS 동일 리소스 한도 재실행: BLOCKED**. 일회용 AWS Docker 실행을 요청했으나 도구 보안 통제에서 요청 자체가 차단됐다. 실행되었다고 표시하지 않았고, 미리 전송한 자체 테스트 스크립트 임시 디렉터리를 제거했다. AWS에서는 앞선 [취소 실험](../aws-rebind-001/summary.md)의 별도 컨테이너 강제 중단·PID 제거가 **PASS**였으나, 이번 10초/동시성 실제 구동은 **NOT_RUN/BLOCKED**다.
- 소스: [aws_limits_probe.py](../../aws_limits_probe.py), 정규화 및 요청 상한: [guarded_http.py](../../guarded_http.py). **SP-07/07-E/F 전체 IN_PROGRESS**.
