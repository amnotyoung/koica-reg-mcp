# koica-reg-mcp

**KOICA 현행 규정 149개를 MCP로 검색·조회.** 한국국제협력단 내부 규정을 **키워드 + 의미 기반 하이브리드 검색** + 본문 직접 조회 + 인용 검증(제목 환각까지) + 상호참조 그래프 + **규정 정비 레이더**로, MCP 호환 클라이언트(Claude Desktop·claude.ai·Claude Code·Codex·Cursor 등)에서 사용합니다. 설치 없는 **원격 MCP**와 사용자 PC에서 직접 실행하는 **로컬 MCP**를 모두 지원합니다. 규정 원본은 [ALIO(공공기관 경영정보 공개시스템)](https://www.alio.go.kr/item/itemOrganList.do?apbaId=C0146&reportFormRootNo=21110)에서 가져오며, 원격 서버는 자동 동기화되고 로컬 설치본은 사용자가 원하는 시점에 갱신할 수 있습니다.

[![MCP](https://img.shields.io/badge/MCP-streamable--http-blue)](https://modelcontextprotocol.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 업무 중심 규정 지도 프로토타입

부서별 업무분장을 출발점으로 규정 간 관계를 시각적으로 탐색하는 웹 화면을 제공합니다. 설치 없이 <https://amnotyoung.github.io/koica-reg-mcp/>에서 열 수 있고(GitHub Pages, 단일 HTML), KOICA 공식 서비스가 아닌 비공식 개인 제작 프로토타입입니다. 같은 규정 데이터를 쓰지만 MCP 서버와 따로 배포되며, 지도만 바뀐 커밋은 MCP 서버를 재배포하지 않습니다. 업무분장과 근거 조문을 읽고 작성한 역할·이유·적용조건을 보여주며, 미검토 업무는 자동 연결하지 않습니다. 규정 간 자동 추출 참조와 내용검토 관계도 구분합니다. 실행 방법과 검토 범위는 [규정 지도 안내](regulation_map/README.md)를 참고하세요.

## 🚀 사용 방법 선택

| 방식 | 추천 대상 | 서버 비용 | 데이터 갱신 |
|---|---|---:|---|
| **원격 MCP** | 설치 없이 바로 쓰고 항상 같은 최신 데이터를 쓰려는 사용자 | 운영자가 부담 | 서버가 주간 자동 동기화 |
| **로컬 MCP** | 원격 서버 없이 자기 PC에서 검색 엔진을 실행하려는 사용자·기관 | 없음 | 사용자가 `update` 또는 `sync_from_alio` 실행 |

두 방식은 동일한 검색·조회·검증 도구 8개를 제공합니다. 로컬 MCP에는 자기 설치본을 관리하기 위한 `update`·`sync_from_alio`·`find_questions` 3개가 추가됩니다.

### 옵션 A — 원격 MCP: 설치 불필요

**이건 이미 배포된 원격 MCP 서버입니다.** `clone`·`pip`·`build` 없이, 쓰는 클라이언트에 아래 URL 하나만 등록하면 끝입니다:

```
https://koica-reg-mcp.fly.dev/mcp
```

| 클라이언트 | 등록 방법 |
|---|---|
| **Claude Desktop / claude.ai (웹)** | 설정 → 커넥터 → *커스텀 커넥터 추가* → "원격 MCP 서버 URL"에 위 주소 입력 |
| **Claude Code** | `claude mcp add --transport http koica-reg https://koica-reg-mcp.fly.dev/mcp` |
| **Codex** | `codex mcp add koica-reg --url https://koica-reg-mcp.fly.dev/mcp` |

등록·재시작 후 규정을 자연어로 물으면 됩니다 — 예: *"KOICA 승진 가점 규정 찾아줘"*, *"인사규정 제11조 보여줘"*. 공개 서버라 인증·토큰이 필요 없습니다.

규정 검색·조회·인용 검증에 필요한 도구 8개가 전부 제공되며(→ [도구](#도구)), **데이터 최신화도 서버가 알아서 합니다** — 사용자가 동기화나 업데이트를 실행할 일은 없습니다. 다만 서버가 유휴 시 자동 절전하므로, 한동안 쓰지 않다 접속하면 첫 요청이 수 초 지연될 수 있습니다(재시도 시 즉시 연결).

> 원격 방식을 선택했다면 `git clone`은 필요 없습니다. 로컬 MCP를 선택하거나 소스를 수정·기여·자체 호스팅하려면 아래 설치 절차를 따르세요.

### 옵션 B — 로컬 MCP: 사용자 PC에서 직접 실행

공개 원격 서버를 거치지 않고 `koica_mcp_server.py`를 사용자 PC에서 `stdio` 프로세스로 실행합니다. 별도의 VM·도메인·TLS·서버 운영비가 필요 없고, 의미 검색도 외부 임베딩 API 없이 로컬 ONNX 모델로 처리합니다.

- Python 3.11 이상
- 설치공간 약 400~500MB(운영체제와 Python 환경에 따라 달라짐)
- 의미 검색 시 CPU 코어 1개를 짧게 사용하며 GPU는 필요 없음
- 검색 런타임은 512MB 메모리 환경에서도 동작하도록 설계되어 일반적인 8GB RAM 사무용 PC에서 부담이 크지 않음
- 사용자별 설치·업데이트가 필요하고, 여러 클라이언트가 각각 `stdio` 서버를 실행하면 메모리 사용량이 늘어날 수 있음

자세한 설치와 Claude Desktop·Claude Code·Codex 등록 방법은 [로컬 MCP 설치](#로컬-mcp-설치)를 참고하세요.

> 브라우저에서만 실행되는 클라이언트는 사용자 PC의 로컬 `stdio` 프로세스를 직접 시작할 수 없습니다. claude.ai 같은 웹 전용 환경에서는 원격 MCP를 사용하고, 로컬 MCP는 Claude Desktop·Claude Code·Codex 같은 로컬 실행 클라이언트에 연결하세요.

> 로컬 MCP는 검색과 임베딩 추론을 PC 안에서 수행하지만, 연결한 AI 클라이언트가 질문과 검색 결과를 모델 제공자에게 전송할 수 있습니다. 기관 환경에서는 생성형 AI 이용·자료 반출 정책을 별도로 확인하세요.

---

> KOICA 직원이 일하다 "이거 인사규정 몇 조에 있더라?" 싶을 때, AI 어시스턴트에게 자연어로 물어보면 정확한 조문과 본문이 즉시 나옵니다.

---

## 무엇을 해결하나

- **참조 시간 단축** — 149개 규정을 매번 열어 Ctrl+F 하는 대신, 자연어 한 줄로 조문 단위 검색
- **표현이 달라도 검색** — 정확한 규정 용어를 몰라도 로컬 multilingual-E5 의미 검색이 의역·유사 표현의 후보 조문을 보완
- **현행본 갱신** — 원격 서버는 ALIO의 KOICA 규정 목록을 주기적으로 자동 수집하고, 로컬 설치본은 사용자가 원하는 시점에 같은 동기화를 실행
- **인용 검증** — 보고서·답변에 들어간 "{규정명} 제N조" 인용이 실제로 존재하는지 자동 교차검증 (LLM 환각 방지)
- **상호참조 자동 추적** — 어떤 조문이 시행세칙·관련 지침의 어디로 연결되는지 양방향 그래프
- **시험 준비 보조** — KOICA 채용·승진 시험 응시자가 자기 정답을 근거 조문으로 검증

이 서버 자체가 답변 문장을 생성하는 RAG 애플리케이션은 아닙니다. MCP 서버는 관련
조문을 검색·조회해 근거를 반환하고, 연결한 Claude·Codex 등의 클라이언트 LLM이 그
근거로 답변을 작성합니다. 즉 전체 사용 흐름에서는 RAG의 **검색(retrieval) 계층**을
담당하며, 생성 모델이나 외부 임베딩 API를 서버 안에 두지 않습니다.

---

## 인덱싱 범위 (현행 규정 149개, 약 6,400개 조문)

ALIO의 KOICA 규정 목록(`apbaId=C0146`)에 게시된 **현행 규정 전체**를 자동 수집합니다. 별도의 "분야" 분류 대신, 규정명으로 곧바로 찾도록 설계했습니다 — 주 사용 축은 **규정명(`source`) + 키워드·의미 하이브리드 검색**입니다.

| 규정 유형 | 규정 수 | 예시 |
|---|---|---|
| 규정 | 49 | 인사·복무·보수·직제규정, 회계규정, 국별협력사업 규정, 조달 및 계약규정 … |
| 지침 | 86 | 채용업무처리지침, 근무성적평가지침, 환경·사회 세이프가드 이행지침 … |
| 시행세칙 | 11 | 인사규정 시행세칙, 직제규정 시행세칙, 글로벌연수사업 규정 시행세칙 … |
| 정관·기준·세칙 | 3 | 한국국제협력단 정관, 오다(ODA)전문가 자격관리 기준 … |

> 규정 유형은 규정명에서 자동 도출되며 `category` 필터로 쓸 수 있으나(선택), 대부분의 질의는 규정명·본문 검색으로 충분합니다.
> 외부 법령(공공기관운영법·국제개발협력기본법·국가공무원법 등)은 KOICA 규정이 아니라 이 도구가 다루지 않습니다. 함께 인용되는 외부 법령은 [`korean-law-mcp`](https://github.com/chrisryugj/korean-law-mcp)를 병행하세요 (아래 "함께 쓰면 좋은 도구").

---

## 로컬 MCP 설치

이 절차는 원격 서버 없이 규정 검색을 사용하거나, 코드를 수정·기여·자체 호스팅하려는 경우에 사용합니다. 로컬 설치는 원격과 같은 검색 도구 8개에 더해 관리용 3개(`update`·`sync_from_alio`·`find_questions`)를 노출하고, ALIO 동기화를 직접 실행할 수 있습니다(→ [로컬 설치 전용 도구](#로컬-설치-전용-관리동기화용)). 직접 호스팅하려면 `server_http.py`(FastMCP streamable-http) + `Dockerfile`·`fly.toml`(Fly.io)을 참고하세요.

### 1. 설치

Python 3.11 이상이 필요합니다.

```bash
git clone https://github.com/amnotyoung/koica-reg-mcp.git
cd koica-reg-mcp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock.txt
python semantic_search.py download-model
python koica_search.py build --strict-semantic
```

Windows PowerShell에서는 가상환경 활성화 명령만 `.venv\Scripts\Activate.ps1`로 바꾸면 됩니다.

현재 추출본 기준으로 빌드하면 `data/index.json`에 6,396개 조문(본칙 4,200 + 부칙 2,196)과 1,313개 별표·별지가 인덱싱되고, `data/semantic_vectors.npy`와 `data/semantic_meta.json`에 의미 검색 인덱스가 생성됩니다. 최초 한 번 약 124MB의 고정 multilingual-E5 모델을 사용자 캐시(`~/.cache/koica-reg-mcp/multilingual-e5-small`, 운영체제에 따라 다름)에 내려받습니다. 모델 추론은 로컬에서 실행되며 검색어를 외부 API로 보내지 않습니다. (본칙 조문은 부칙과 분리 태깅되어 조회 시 본칙이 우선됩니다.)

### 2. CLI로 바로 써보기

```bash
python3 koica_search.py search "인사위원회 구성" --source 인사규정
python3 koica_search.py search "아이 때문에 몇 달 회사를 쉬고 싶다" --mode hybrid
python3 koica_search.py get "인사규정" "제11조"
python3 koica_search.py verify "인사규정 제11조에 따라 인사위원회를 둔다"
python3 koica_search.py refs "직제규정" "제9조"
```

### 3. Claude Desktop에 로컬 stdio로 연결

**macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
**Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "koica-reg": {
      "command": "/절대/경로/koica-reg-mcp/.venv/bin/python",
      "args": ["/절대/경로/koica-reg-mcp/koica_mcp_server.py"]
    }
  }
}
```

> `command`에는 위 가상환경의 Python 절대 경로를 적어주세요. Windows에서는 `C:\\절대\\경로\\koica-reg-mcp\\.venv\\Scripts\\python.exe` 형식입니다.

Claude Desktop을 **완전 종료(Cmd+Q)** 후 재실행하면 입력창 하단 도구 메뉴에 `koica-reg` 도구가 보입니다.

### 4. Claude Code에 로컬 stdio로 연결

```bash
claude mcp add --transport stdio koica-reg -- /절대/경로/koica-reg-mcp/.venv/bin/python /절대/경로/koica-reg-mcp/koica_mcp_server.py
claude mcp list
```

### 5. Codex에 로컬 stdio로 연결

```bash
codex mcp add koica-reg -- /절대/경로/koica-reg-mcp/.venv/bin/python /절대/경로/koica-reg-mcp/koica_mcp_server.py
codex mcp list
```

등록 후 Codex를 재시작하면 `koica-reg` 네임스페이스의 도구가 노출됩니다.

---

## 사용 예시

```
"KOICA 인사규정 채용 결격사유 알려줘"
  → search_regulation + get_article 자동 호출, 인사규정 제19조 본문 반환

"이 보고서에 인용된 조문들이 실재하는지 검증해줘"
  → verify_citation, 각 인용을 ok/content_mismatch/not_found/unknown_source로 분류

"직제규정 제9조를 인용한 다른 규정 다 찾아줘"
  → find_references, incoming 그래프 반환 (include_mermaid로 시각화도)

"모규정 개정에 뒤처진 시행세칙·지침 있나?"
  → compliance_radar, 정비 검토 대상 목록 반환

"코이카 규정 ALIO에서 최신으로 동기화해줘"
  → sync_from_alio, alio.go.kr에서 현행본을 다시 받아 재인덱싱
```

---

## 도구

원격 URL을 등록하거나 로컬 MCP를 연결하면 아래 8개가 그대로 제공됩니다. **규정을 찾고·읽고·검증하는 데 필요한 도구는 전부 여기 있습니다.**

| 도구 | 입력 | 반환 |
|---|---|---|
| `search_regulation` | `query, category?, source?, limit?, fuzzy?, include_attachments?, mode?` | 조문 단위 하이브리드 검색 (`mode`=`hybrid`(기본)/`keyword`/`semantic`, `fuzzy`=키워드 음절 bi-gram, `include_attachments`=별표·별지 포함) |
| `get_article` | `source, article` | 정확한 조문 본문 전체 |
| `verify_citation` | `text` | 인용 실재성 검증 + **제목 환각 탐지**(존재하는 조문에 엉뚱한 제목 → `content_mismatch`) |
| `find_references` | `source, article, include_mermaid?` | 정방향·역방향 인용 관계 (`include_mermaid`=flowchart 코드 동봉) |
| `compliance_radar` | `source?` | **규정 정비 레이더** — 시행세칙·지침이 모규정 개정에 뒤처졌는지 대조 |
| `list_attachments` | `source?, category?, kind?, include_deleted?` | 별표·별지 목록 (행정처분 기준표, 서식 등) |
| `get_attachment` | `source, label` | 별표·별지 본문 전체 (예: `"별표 1"`, `"[별지 제3호 서식]"`) |
| `list_sources` | `category?` | 인덱싱된 규정 목록과 조문 수 |

규정을 특정한 결과에는 `revision`(개정판), `page_url`(ALIO에서 원문을 열 수 있는 개별 공시 페이지), `collected_at`(그 판본을 수집한 날짜)이 들어갑니다. 수집 기록에 해당 규정명과 개정일이 일치하는 값이 없으면 링크와 수집일은 `null`입니다.

`verify_citation`은 “인사규정 제1조 및 제2조”처럼 이어진 인용에서 규정명을 공유합니다. 새로 명시한 규정명을 확인할 수 없으면 `unknown_source`를 반환합니다. `find_references`에 “인사”처럼 여러 규정에 해당하는 이름을 주면 `ambiguous_source`와 규정명 목록(`candidates`)을 반환합니다. 원하는 규정명을 골라 같은 조문 번호로 다시 조회하세요.

> `category`는 규정 유형(규정/시행세칙/지침/기준/정관) 필터입니다. 대부분은 `source`(규정명)나 본문 검색이 더 정확합니다.
> 의미 모델이나 의미 인덱스를 열 수 없으면 `hybrid` 검색은 요청을 실패시키지 않고 기존 키워드 검색으로 자동 전환하며, 결과의 `search_mode`가 `keyword_fallback`으로 표시됩니다.
> `verify_citation`은 한 번에 텍스트 20,000자·인용 200건까지 검증합니다. 이를 넘으면 앞부분만 검증하고 마지막에 `status`가 `truncated`인 항목으로 미검증 건수를 알려 주니, 긴 문서는 나눠서 요청하세요.

### 로컬 설치 전용 (관리·동기화용)

아래 3개는 저장소를 clone해 stdio 서버(`koica_mcp_server.py`)로 돌릴 때만 노출됩니다. 데이터 재수집·저장소 갱신 같은 **운영자 작업용**이라 규정 검색에는 필요하지 않으며, 그래서 공개 원격 서버에서는 제외했습니다.

| 도구 | 입력 | 반환 |
|---|---|---|
| `sync_from_alio` | `timeout_sec?` | **ALIO에서 현행 규정 재수집 → 다운로드 → 추출 → 재빌드** |
| `update` | — | `git pull + build`로 저장소 갱신, 변경 요약 + OS별 재시작 안내 반환 |
| `find_questions` | `query?, question_id?` | 시험문제 데이터 + 근거 조문 자동 매핑 |

---

인용 검증의 `verification_scope`는 규정명(`source`), 조문 존재(`article`), 제목까지 대조(`article_and_title`) 중 어디까지 검사했는지 표시합니다. `ok`여도 `claim_verified`는 `null`입니다. 주장이 실제 조문과 일치하는지는 원문을 대조하세요. 부칙을 확인할 때는 “인사규정 부칙 제1조”처럼 명시하세요.

## 업무분장으로 조문 찾기

기본 하이브리드 검색은 직제규정 시행세칙 별표 4·5의 업무와 AI가 부분 검토한 규정 연결을 참고합니다. “해외사무소 다자협력사업 종료 보고”, “해외사무소 프로젝트 종료 보고”처럼 업무를 담당하는 곳과 사업 유형을 같이 적으면 서로 다른 근거를 구분하는 데 도움이 됩니다. 업무가 모호하면 업무 연결을 적용하지 않고 일반 검색 결과를 제공합니다.

- `duty_match`는 순위에 반영한 부서, 업무명, 우선순위와 근거 범위를 표시합니다. `reviewed_article`은 검토한 조문, `related_source`는 비슷한 업무의 규정에서 일반 검색이 찾은 조문입니다. 두 검색 경로에 없던 조문을 업무 연결로 추가하면 `matched_by`는 `duty`입니다.
- `core`는 먼저 볼 규정, `supporting`은 함께 확인할 자료입니다. 해당 상황에만 필요한 조건부 연결은 제외합니다. 업무 연결 자체로 사무소장의 전결권이나 업무상 의무를 판단할 수 없습니다. 과거 위임전결표는 검색 순위에 사용하지 않습니다.
- 규정명 필터, 별표 포함 검색, 부칙 관련 검색 및 키워드·의미 단독 모드에는 이 보강을 사용하지 않습니다. 조문 번호를 직접 지정한 조회도 기존 경로를 유지합니다.
- `python3 regulation_map/export_search.py`는 지도 검증을 거친 연결을 `data/duty_links.json`에 내보냅니다. 업무 검토를 변경한 뒤 이 파일도 갱신합니다. 검색 시 색인에 수록된 문서 단위로 내용을 대조하여 개정된 문서에 의존하는 연결을 제외합니다. 직제규정 시행세칙이나 그 별표가 바뀌면 전부 제외합니다.
- `python3 regulation_map/duty_eval.py --split test`는 기본적으로 개발용 업무의 연결만 사용합니다. `--links off`는 연결을 끈 비교용 검색, `--links all`은 등록된 업무를 그대로 재조회하는 기능 점검입니다. `python3 tests/evaluate_office_search.py`는 해외사무소 예문을 비교합니다.

## 규정 정비 레이더 (`compliance_radar`)

**"모규정이 개정됐는데 시행세칙/지침은 아직 옛날 그대로 아닌가?"** — 규정 담당자가 반복하는 정비 점검을 한 번의 호출로. 각 하위 규정(시행세칙·지침)의 모(母)규정을 이름 규칙·제1조 인용으로 찾아 개정일을 대조하고, 모규정이 더 최근이면 정비 검토 대상으로 플래그합니다.

```
compliance_radar()  →  정비 검토 대상 (예시)
  ⚠️ 임금피크제 운영지침 (2020.06.22)   ← 인사규정 (2026.06.12)   모규정이 ~72개월 뒤 개정
  ⚠️ 유연근무제 운영지침 (2022.06.29)   ← 복무규정 (2026.03.04)   모규정이 ~45개월 뒤 개정
  ⚠️ 직제규정 시행세칙 (2026.01.19)     ← 직제규정 (2026.06.12)   모규정이 ~5개월 뒤 개정
```

한국 조례 정비 관행(상위법 개정 추적)을 KOICA 규정 체계(규정 ↔ 시행세칙 ↔ 지침)에 옮긴 기능입니다.

---

## 현행성 유지 — 원격 자동 동기화·로컬 업데이트

> ✅ **원격 커넥터 사용자는 아무것도 할 필요가 없습니다.** 서버가 아래 ①로 현행본을 유지하고 재배포까지 자동으로 이어집니다. ②③은 저장소를 직접 clone해 운영하는 경우의 방법입니다.

규정은 정기적으로 개정됩니다. 이 저장소는 세 갈래로 최신을 유지합니다.

### ① 자동 (원격 커넥터에 적용) — GitHub Actions 주간 동기화

`.github/workflows/alio-sync.yml`이 **매주** ALIO를 다시 조회해 현행본을 받아오고,
변경이 감지되면 `auto/alio-sync` 브랜치와 PR을 생성합니다. 자동 검증을 모두
통과한 PR은 squash 병합되고 Fly.io 재배포까지 이어지므로 사람의 정기 확인이
필요하지 않습니다.

ALIO가 해외 GitHub-hosted runner의 연결을 제한하므로 원문 수집·HWP 변환은
도쿄 Fly.io 머신의 임시 작업공간에서 수행합니다. 검증된 결과만 GitHub Actions로
가져오며 운영 중인 MCP 데이터 파일을 직접 수정하지 않습니다.
동기화 직전 의미 검색 일시정지 표식을 만들고 머신을 재시작해 ONNX 메모리를
비웁니다. 변환 중 들어오는 요청은 키워드 검색으로 자동 폴백하며, 완료 시 표식을
제거합니다. 비정상 종료로 표식이 남아도 2시간 뒤 의미 검색이 자동 복구됩니다.

동기화에는 네트워크 재시도와 데이터 손실 안전장치가 적용됩니다. ALIO 응답이나
문서 변환 결과가 기존 규정 수의 90% 미만이면 기존 데이터를 교체하지 않고 실행을
실패시킵니다. 기존 규정 삭제, 중복 규정명, 개정일 역행도 자동 병합하지 않으며,
키워드·의미 검색 인덱스의 엄격 빌드가 모두 성공해야 반영됩니다.

### ② 로컬 설치 사용자 — `sync_from_alio` 도구 / CLI

지금 당장 최신이 필요하면 Claude에게 "코이카 규정 ALIO에서 최신으로 동기화해줘"라고 요청(`sync_from_alio` 도구)하거나, 터미널에서:

```bash
python3 alio_sync.py          # ALIO 조회→다운로드→추출→재빌드
python3 alio_sync.py --fresh  # 캐시 무시하고 처음부터
```

> 동기화에는 **Node.js 24 이상**이 필요합니다(문서 추출에 `npx kordoc` 사용). 조회·검색 자체에는 불필요합니다. 전 규정 다운로드·추출로 수 분이 걸립니다.

### ③ 로컬 설치 사용자 — `update`로 최신 받기

로컬 stdio 서버를 붙인 Claude Desktop 채팅에서 "koica 도구 최신으로 업데이트해줘" → `update` 도구가 `git pull + 재빌드`를 자동 실행합니다. 데이터만 바뀐 경우 재시작 없이 즉시 반영, `.py`가 바뀐 경우 OS별 재시작 안내가 함께 출력됩니다.

**동기화 파이프라인** (`alio_sync.py`):
`ALIO 목록 조회 → 각 규정의 현행본(최신 개정본) 해석 → HWP 다운로드 → kordoc로 Markdown 추출 → Format A 정규화 → data/extracted/*.md + sources.json → 키워드·의미 인덱스 재빌드`

### 최신 규정 Markdown 폴더

프로젝트의 **`data/extracted/`**가 규정별 최신 Markdown을 모아 두는 폴더입니다.
파일명은 `유형_규정명.md`이며, 다른 검색·임베딩 프로그램에서도 이 폴더를 입력으로
사용할 수 있습니다. 규정명·개정일·원본 파일 번호는 `data/sources.json`에 기록합니다.

동기화 결과를 모두 검증한 후 신규 규정은 추가하고, 내용이 달라진 파일만 교체합니다.
내용이 같은 파일과 `sources.json`은 수정 시각을 그대로 유지합니다. 기존 규정이
수집 목록에서 사라지면 자동 삭제하지 않고 동기화를 중단합니다. 같은 규정의 유형이
바뀌어 파일명이 변경되는 경우에는 새 파일을 반영한 뒤 이전 파일명을 정리합니다.

주간 자동 동기화는 GitHub 저장소와 원격 서버에 반영됩니다. PC의 프로젝트 폴더는
`git pull --ff-only` 또는 로컬 MCP의 `update`로 받아야 갱신됩니다.

---

## 운영 사용량 — Fly Metrics / Grafana

원격 서버는 개인정보 없이 MCP 도구 호출 횟수만 `/data/usage.db`에 누적합니다.
`usage_metrics.py`가 이 값을 내부 포트 `9091`의 Prometheus 형식으로 제공하고,
`fly.toml`의 `[metrics]` 설정을 통해 Fly managed Prometheus가 수집합니다. 이 포트는
공개 `http_service`에 연결되지 않으므로 외부 사용자는 통계를 직접 조회할 수 없습니다.

Fly Dashboard에서 앱의 **Metrics → Grafana**를 연 뒤 아래 메트릭을 조회할 수 있습니다.

| 메트릭 | 의미 |
|---|---|
| `koica_reg_mcp_calls_total` | 전체 MCP 도구 호출 누적 |
| `koica_reg_mcp_tool_calls_total{tool="…"}` | 도구별 호출 누적 |
| `koica_reg_mcp_weekly_calls{week_start="YYYY-MM-DD"}` | KST 월요일 기준 주차별 호출 |
| `koica_reg_mcp_weekly_tool_calls{week_start="…",tool="…"}` | 주차·도구별 호출 |

주차별 막대그래프는 Grafana에서 `koica_reg_mcp_weekly_calls`를 **Instant** 쿼리하고,
범례를 `{{week_start}}`, 시각화를 Bar chart로 선택하면 됩니다. CLI 원자료 조회는
`fly ssh console --app koica-reg-mcp --command "python3 /app/stats_cli.py"`를 사용합니다.

> 이 값은 고유 사용자 수가 아니라 성공·실패를 포함한 MCP 도구 진입 횟수입니다.
> 검색어, 응답, IP, 사용자·세션 식별자는 저장하지 않습니다.

---

## 데이터 구조

```
data/
├── extracted/                  # 규정별 .md 추출본 (유형_규정명.md)
│   ├── 규정_인사규정.md
│   ├── 지침_채용업무처리지침.md
│   ├── 시행세칙_인사규정 시행세칙.md
│   └── 정관_한국국제협력단 정관.md
├── sources.json                # 규정 매니페스트 (이름·유형·개정일·fileNo·origin)
├── index.json                  # 조문·별표 키워드 인덱스 (빌드 산출물, gitignored)
├── semantic_vectors.npy        # 조문·별표 검색 청크 의미 벡터 (빌드 산출물, gitignored)
├── semantic_meta.json          # 모델·본문 해시 및 벡터 메타데이터 (gitignored)
└── _cache/                     # 동기화 캐시: HWP·원시 md (gitignored)
alio_sync.py                    # ALIO 동기화 파이프라인
koica_search.py                 # 인덱싱·검색 엔진 + CLI
semantic_search.py              # E5 모델 다운로드·검증·ONNX 추론·벡터 인덱싱
koica_mcp_server.py             # 로컬 stdio MCP 서버 (11개 도구)
```

의미 모델은 기본적으로 저장소 밖의 사용자 캐시에 보관됩니다. 위치를 고정해야 하는 배포 환경은 `KOICA_SEMANTIC_MODEL_DIR`로 지정할 수 있으며, Docker 이미지는 `/opt/koica-semantic-model`을 사용합니다. 저메모리 운영 환경에서 배치 작업과 겹치지 않게 하려면 `KOICA_SEMANTIC_PAUSE_FILE`에 일시정지 표식 경로를 지정할 수 있습니다.

### 증분 임베딩과 CI 인덱스 전달

`build --strict-semantic`은 이전 `semantic_vectors.npy` / `semantic_meta.json`을 청크 캐시로 사용합니다. 실제 입력(규정명·장·조문 제목·본문)의 SHA-256이 같고 모델·토크나이저·인코더 코드·추론 라이브러리 버전이 같으면 벡터를 재사용합니다. 캐시에 없는 입력만 임베딩합니다. 조문 순서와 연결 정보는 항상 다시 만들고 삭제된 청크는 새 인덱스에서 제외합니다. 변경이 없으면 모델 다운로드·적재도 생략합니다.

최초 계산은 기존 청크 순서와 배치 구성을 유지합니다. 동적 int8 양자화 모델은 배치 구성에 따라 작은 수치 차이가 생길 수 있으므로, 중복 입력의 기존 벡터도 발생 순서대로 보존합니다. 증분 결과는 같은 빌드의 재사용에서 동일하게 유지되며, 검색 품질은 CI에서 의역·일반 질문과 업무분장 사례로 검증합니다.

캐시가 없거나 파일 해시·형식·임베딩 설정이 맞지 않으면 전체 재생성합니다. 이전 스키마에서 처음 갱신할 때도 한 번은 전체 계산이 필요합니다. 강제로 재계산하려면 다음 명령을 사용합니다.

```bash
python koica_search.py build --strict-semantic --force-embed
```

CI와 ALIO 동기화는 마지막으로 검증한 벡터 쌍을 GitHub Actions cache에 보관합니다. 캐시는 삭제·만료될 수 있으며, 그때는 원문으로부터 정상적으로 전체 재생성합니다. ALIO는 배포를 호출하기 전에 캐시를 저장하므로 배포 CI에서도 변경분 벡터를 재사용할 수 있습니다.

배포 CI는 인덱스를 생성하고 검색 품질을 검증한 뒤 `index_artifact.py pack`으로 패키징합니다. 같은 workflow run의 배포 job이 `search-index-<commit>` artifact를 `docker-index/`에 내려받습니다. Docker는 `KOICA_INDEX_SOURCE=prebuilt`에서 커밋, 규정 원문, 생성 코드·의존성, 파일 SHA-256 및 조문 매핑을 확인하고 그대로 설치합니다. 이 경로에서는 임베딩을 실행하지 않으며, 누락되거나 오래된 artifact는 빌드 실패로 처리합니다. Artifact 보관 기간은 14일이며 만료된 실행은 전체 workflow를 다시 실행해야 합니다. 실패한 배포 job만 재실행하는 경우에는 같은 실행의 기존 artifact를 재사용합니다.

로컬에서도 검증된 인덱스를 Docker에 전달할 수 있습니다.

```bash
python koica_search.py build --strict-semantic
python tests/evaluate_semantic_quality.py
python index_artifact.py pack --revision "$(git rev-parse HEAD)"
docker build --build-arg KOICA_INDEX_SOURCE=prebuilt \
  --build-arg KOICA_INDEX_REVISION="$(git rev-parse HEAD)" -t koica-reg-mcp .
```

일반 `docker build .`의 기본값은 `auto`입니다. `docker-index/manifest.json`이 있으면 검증 후 재사용하고, 없으면 기존처럼 이미지 안에서 인덱스를 생성·검증합니다. 원문이나 코드가 바뀌었는데 이전 artifact가 남아 있으면 먼저 새로 패키징해야 합니다. `docker-index/`의 산출물은 Git에 커밋하지 않습니다.

---

## 검색 품질 검증

의미 인덱스를 만든 뒤 저장소 루트에서 실행합니다.

```bash
python tests/evaluate_semantic_quality.py --duties --report quality.json
python tests/ablate_search.py --out outputs/search-ablation
```

- 첫 명령은 배포 전·ALIO 동기화 CI에서 실행합니다. 기준 조문과 같은 번호의 부칙은 오답으로 처리합니다. 기존 의역·일반 질문, 주요 업무 지표, 사례 수와 직접 조회를 검사하며 새 주제 질문은 진단용입니다. 규정 지도 파일을 제외한 로컬 Docker 빌드에서는 업무 검사만 생략합니다.
- 업무분장 평가에서는 같은 질문의 검토 결과를 검색에 사용하지 않도록 개발용 연결만 불러와 시험용 질문을 채점합니다. 검토가 오래된 업무는 평가에서 빠지며 대상이 너무 적으면 검사가 실패합니다. `unlisted_share`는 검토 목록 밖의 결과 비율입니다. 관련성이 없는 결과로 확정할 수는 없습니다.
- 두 번째 명령은 [실험 설정](tests/search_protocol.json)의 A~I 구성을 각각 독립된 프로세스에서 비교합니다. `--jobs 3`으로 병렬 실행할 수 있습니다. 실행별 JSON에는 순위와 업무별 점수를, `summary.json`에는 중앙값과 입력 해시를 기록합니다. 시간·메모리는 같은 환경에서 비교하세요.

## 새 규정 추가·오류 신고

ALIO 규정 목록에 올라오는 규정은 자동 동기화로 반영되므로 별도 요청이 필요 없습니다. 다만 **추출 품질 오류**(조문 누락·표 깨짐 등)나 **ALIO에 없는 문서** 추가는 이슈로 알려주세요.

- [버그·정확도 신고](../../issues/new?template=bug-report.md)
- [규정 관련 요청](../../issues/new?template=regulation-update.md)

---

## 함께 쓰면 좋은 도구

KOICA 규정에 자주 등장하는 외부 법령(공공기관운영법, 국제개발협력기본법, 국가공무원법, 청탁금지법 등)을 더 깊이 다루려면 [`korean-law-mcp`](https://github.com/chrisryugj/korean-law-mcp)를 함께 사용하세요. 두 MCP를 동시에 활성화하면 Claude가 자연어 질의에서 양쪽을 자동 호출해, **한 번 질문에 KOICA 규정 + 한국 법령 통합 답변**을 받을 수 있습니다.

---

## 기술 메모

- **검색 엔진**: 키워드 검색과 multilingual-E5 의미 검색 결과를 결합하고 규정명·조문 제목과의 일치도를 반영합니다. 기본 검색은 부칙을 요청하지 않으면 부칙 순위를 낮추고, 규정 필터가 없으면 같은 규정의 반복 노출을 줄입니다.
- **조문 번호 검색**: 기본 모드에서 “복무규정 22조”처럼 정확한 규정명과 조문 번호를 지정하면 본칙에서 직접 찾습니다. 해당 번호가 없으면 빈 목록을 반환합니다. 전문은 `get_article`로 조회하세요.
- **로컬 의미 모델**: [`intfloat/multilingual-e5-small`](https://huggingface.co/intfloat/multilingual-e5-small) ONNX 양자화 모델(고정 리비전·SHA-256 검증). 외부 임베딩 API나 API 키 불필요
- **런타임 의존성**: `mcp` + 고정 버전 `numpy`·`onnxruntime`·`sentencepiece` (PyTorch·Transformers·벡터 DB 없음)
- **동기화**: `alio_sync.py` — ALIO REST(JSON) 조회 + [`kordoc`](https://www.npmjs.com/package/kordoc)(HWP→Markdown, Node) + Format A 정규화
- **macOS NFD 자모 분해** 자동 정규화
- **두 가지 추출 포맷 지원**: 마크다운 정형(`### 제N조`) 및 평문 PDF(`제N조(...) ...`)
- **검색 알고리즘**: 한국어 stopword·토큰 IDF substring·음절 bi-gram fuzzy의 키워드 검색 + KOICA 도메인 표현 보강 + 384차원 E5 코사인 유사도 + reciprocal-rank fusion(각 채널 1위 보존)
- **별표·별지 분리 인덱싱**: 본문 조문 검색에서 서식·기준표 노이즈 제거
- **인덱스 안전성**: 모델 리비전·본문 해시·벡터 차원을 검증해 오래되거나 다른 본문의 의미 인덱스를 사용하지 않음
- **인덱스 캐싱**: 조문은 메모리에, 의미 벡터는 NumPy 메모리맵으로 로드해 매 호출 시 재사용
- **검색 품질 검사**: 동기화와 배포 전에 [사전 기준](tests/search_protocol.json)으로 상위 조문 적중 수, 직접 조회, 업무별 규정 회수율을 검사합니다.

---

## 로드맵

- [x] v1.0 — 조문 단위 검색, 본문 조회, 인용 검증, 상호참조, 시험문제 매핑
- [x] v1.2 — `update` 도구: 자연어로 git pull + build
- [x] v1.3 — 음절 bi-gram fuzzy 매칭
- [x] v1.4 — 별표·별지 분리 인덱싱 + `list_attachments`/`get_attachment`
- [x] v2.0 — **ALIO 자동 동기화**: 현행 규정 149개로 확장, `alio_sync.py` 파이프라인 + `sync_from_alio` 도구 + 주간 GitHub Actions. 규정 유형 기반 태깅으로 전환.
- [x] v2.1 — **규정 정비 레이더**(`compliance_radar`): 시행세칙·지침 vs 모규정 개정 대조. `verify_citation` 제목 환각 탐지(`content_mismatch`). `find_references` mermaid 그래프 출력. 자동 동기화를 PR 방식으로 전환(브랜치 보호 대응) + kordoc 버전 고정.
- [x] v2.2 — **정확성 대수술**(적대적 검토 반영): 인라인 본문 조문 대량 누락 수정(3,831→6,392 조문, +67%), 부칙(附則) 네임스페이스 분리로 조번호 충돌 해소, source 정확일치 우선(형제 규정 오혼입 차단), verify 제목검증 강화(환각 미탐·정의구 오탐 수정), 정비 레이더 정규화(미탐 12→15) + no_parent 노출, 별표 라벨 경계 매칭.
- [x] v2.3 — **원격 MCP 서버**(`server_http.py`, FastMCP streamable-http): Fly.io 배포로 설치 없이 커넥터 URL 하나(`https://koica-reg-mcp.fly.dev/mcp`)로 연결. 공개판은 읽기 8개 도구 노출(관리·시험문제 제외), 로컬 stdio는 전체 11개 유지.
- [x] v2.4 — **하이브리드 검색**: 기존 IDF 키워드 검색과 로컬 multilingual-E5 의미 검색을 순위 융합해, 규정 원문과 워딩이 다른 자연어 질의의 재현율 개선. 모델·벡터 해시 검증과 키워드 자동 폴백 포함.

---

## 라이센스

- **코드**: MIT License (→ [LICENSE](LICENSE)). Copyright (c) 2026 amnotyoung.
- **의미 검색 모델**: [`intfloat/multilingual-e5-small`](https://huggingface.co/intfloat/multilingual-e5-small), MIT License. 저장소에는 모델 파일을 커밋하지 않으며 빌드 시 고정 리비전을 검증해 내려받습니다.
- **규정 데이터**(`data/extracted/*.md` 등): MIT 적용 대상이 **아닙니다.** 원저작권은 **한국국제협력단(KOICA)**에 있으며, KOICA가 [ALIO 공공기관 경영정보 공개시스템](https://www.alio.go.kr/item/itemOrganList.do?apbaId=C0146&reportFormRootNo=21110)을 통해 공표한 자료를 조문 단위로 추출·정규화한 것입니다. 이용 근거는 「저작권법」 제24조의2(공공저작물의 자유이용) 및 공공데이터 이용입니다.

코드·데이터의 구분, 출처, 면책은 [NOTICE](NOTICE)에 정리돼 있습니다.

> ⚠️ 본 데이터는 참조·업무 보조용이며 정확성을 보증하지 않습니다. **법적 효력이 있는 공식·최신 규정본은 반드시 [ALIO](https://www.alio.go.kr) 또는 KOICA 공식 채널에서 확인**하세요.
