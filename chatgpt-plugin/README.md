# KOICA 공개규정 검색(비공식) 제출 준비

[OpenAI 제출 가이드](https://developers.openai.com/plugins/deploy/submission) · [심사 지침](https://developers.openai.com/plugins/plugin-guidelines) · [제출 화면](https://platform.openai.com/plugins)

## 공개 전 확인

1. [개발자 인증](https://platform.openai.com/settings/organization/general)을 완료하고 제출 조직과 프로젝트를 선택한다. 표시명 KOICA 공개규정 검색(비공식)과 개발자명 amnotyoung은 임시 값이다. 인증한 게시자와 소개 페이지의 운영 주체가 일치하도록 확인한다.
2. [개인정보 처리방침](PRIVACY.md)에 Fly.io 및 서버 로그의 실제 보존 기간, 처리 항목, 비공개 문의처를 반영한다. [이용조건](TERMS.md)과 공개 데이터 재사용 범위를 검토한다. 두 문서의 초안 표시를 정리한 다음 공개하고 ZIP에 기재한 네 주소를 로그아웃 상태에서 확인한다.
3. 서버 변경을 배포한다. 이 저장소는 main 머지 시 자동 배포된다. 다른 작업이 섞이지 않도록 변경 파일을 확인한다.
4. 아래 명령으로 저장소 루트에서 새 ZIP을 만든다. ZIP에는 서버 코드, 규정 원문, 인증 정보가 필요 없다.

```sh
mkdir -p outputs
(cd chatgpt-plugin && zip -q ../outputs/koica-public-reg-search-0.1.1.zip .codex-plugin/plugin.json .mcp.json assets/book.svg)
unzip -t outputs/koica-public-reg-search-0.1.1.zip
```

## 대시보드와 시연

- Upload new or existing plugin에서 ZIP을 올리고 Metadata & Skills의 진단을 확인한다.
- MCPs → Connect에서 https://koica-reg-mcp.fly.dev/mcp 와 인증 없음 설정을 확인한다. 포털이 발급한 공개 확인 문자열을 Fly 앱의 OPENAI_APPS_CHALLENGE 환경변수에 지정한다. OpenAI API 키를 넣지 않는다. https://koica-reg-mcp.fly.dev/.well-known/openai-apps-challenge 응답이 해당 문자열과 정확히 일치해야 한다.
- 도구 스캔에서 8개 조회 도구만 노출되는지 확인한다. 모두 자체 색인만 사용하므로 readOnlyHint는 true, destructiveHint와 openWorldHint는 false다.
- [심사 사례](.codex-plugin/plugin.json)의 positive 5개와 negative 3개를 각각 새 대화에서 시연한다. 승진 가점 검색 결과에서 출처를 보여 주고 인사규정 제11조 본문을 연다. 제9999조와 대조해 없는 조문이 검출되는지 확인한다. 정관 목록과 개정일 비교 결과를 보여 준다. 외부 법령 검색, 개인 기록 조회, 신청 접수에는 이 도구가 호출되지 않는지 확인한다. 화면에 계정 정보가 노출되지 않도록 한다.
- Review details에 심사자가 열 수 있는 녹화 링크를 등록한다. 인증이 필요 없는 서비스다. 제출 권한을 가진 사람이 정책 확인 후 Submit for review를 진행한다. 승인 후 공개 시점을 선택한다.
