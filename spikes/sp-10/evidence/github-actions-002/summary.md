# SP-10 GitHub Actions 실제 실행 002

- 실행일: 2026-11-30 KST
- workflow run: `46438842655`
- tested HEAD: `d01a4aaa72f60f4726dc1fb2afc6ca21c833abc2`
- 결과: `completed/success`
- `필수 합성 테스트`: success. GitHub Ubuntu에서 SP-03/04/09/10 회귀 **226 PASS / 2 SKIP**, Django `check --deploy` 실행 성공, 로컬 HTTP 릴리스·롤백 리허설 **15/15 PASS**.
- `합성 후보 생성 (배포하지 않음)`: success. 선행 필수 테스트가 성공한 뒤 tested HEAD에 결속한 합성 후보를 생성했다.
- 후보 artifact: `sp10-synthetic-candidate-46438842655-1`, artifact id `15388312589`, ZIP digest `sha256:8ddb7341e027de969d8361f755d4eac965707724ca0f5706ba845ab6cb24e34c`.
- 후보 manifest의 artifact digest: `5fbfaf91d057b480da2acf715b09f5321fc34674d1f5351a69b854ace8621a4a`.
- ZIP 내부 SHA-256: `index.html` `1419c0d79c0c51ce6ca50897145bb6baaff05a827e84916ffa805d42e67205dd`, `catalog.json` `bd8276715b7629aa33d8057d7090b578d8f76effd20742070dab3773815dd404`, `candidate.json` `89316561b7cef3da1e410f179aec4fe808dc46fbc929daafa7f34eaee9055c7f`.
- 동일 HEAD에서 로컬로 다시 만든 후보의 세 파일을 내려받은 GitHub artifact와 바이트 단위로 대조해 일치함을 확인했다.
- 이 실행 자체는 Cloudflare 배포를 수행하지 않는다. 실제 격리 배포·롤백 검증은 [cloud-release-001](../cloud-release-001/summary.md)에 분리했다.

## 제한

- `main` 보호 규칙에서 두 job을 required check로 저장하는 단계는 GitHub `Confirm access` 재인증이 필요해 **BLOCKED_USER_AUTH**다. 폼에는 `main`, PR 필수, 최신 branch 요구, 두 required check, bypass 금지를 구성했지만 저장 완료로 판정하지 않는다.
- 실제 제품 DB migration, Discord, 외부 안전 원장, 운영 모니터·알림은 이 실행 범위가 아니다.
