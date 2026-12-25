"""KOICA 규정 MCP 서버 (로컬 stdio 엔트리포인트).

Claude Desktop / Cursor / Windsurf 등 MCP 호환 클라이언트에서 로컬 실행.
원격 HTTP 배포는 server_http.py 를 사용합니다 (읽기 도구만 노출).

도구 정의는 register_tools() 한 곳에 모아 두 엔트리포인트(로컬 stdio /
원격 HTTP)가 공유합니다. include_admin / include_questions 플래그로 도구
노출을 제어합니다.

연결 (Claude Desktop):
  ~/Library/Application Support/Claude/claude_desktop_config.json
  {
    "mcpServers": {
      "koica-reg": {
        "command": "/opt/anaconda3/bin/python3",
        "args": ["/절대경로/koica-reg-mcp/koica_mcp_server.py"]
      }
    }
  }
"""

from __future__ import annotations

import subprocess
import sys
from typing import Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

import koica_search as ks
import usage_stats as _usage  # 도구 호출 횟수 집계(개인정보 미수집, best-effort)


# 서버 소개(instructions) — MCP initialize 시 클라이언트(Claude)에 전달되어,
# "이 커넥터가 KOICA 규정 검색용이며 어떤 질문에 어떤 도구를 쓸지"를 알려준다.
# 이게 없으면 클라이언트가 커넥터를 연결해도 도구를 언제 호출할지 몰라 헤맬 수 있다.
SERVER_INSTRUCTIONS = """KOICA(한국국제협력단) 사내 규정 검색·조회 서버입니다.

ALIO에 공개된 KOICA 내부 규정 — 인사·복무·보수·승진·평정·징계·채용·직제·회계·계약·조달·감사·복리후생, 그리고 무상원조·국별협력·민관협력·글로벌연수 등 사업 규정 — 과 그 조문·별표·별지를 다룹니다.

KOICA가 운영하지 않는 독립 검색 서비스입니다. KOICA 규정에 관한 질문에 다음 도구를 사용할 수 있습니다.
- search_regulation: 주제나 키워드로 조문 검색. 일상어 질문은 규정에 쓰일 용어 2~4개로 줄여 검색하고, 맞는 조문이 없으면 다른 용어로 바꿔 다시 검색
- get_article: 규정명+조문번호로 본문 전체 조회
- list_sources: 인덱싱된 규정 목록
- verify_citation: 인용한 "○○규정 제○조"의 실재 여부 검증
- find_references / compliance_radar / list_attachments / get_attachment

외부 법령(국가공무원법·공공기관운영법 등)이 아니라 KOICA 사내 규정에 한합니다. 검색 순위만으로 답하지 말고 조문 본문을 확인하세요. 다시 검색해도 근거가 없으면 찾지 못했다고 답하세요. 답변에는 조문 출처(citation)를 제시하고, page_url이 있으면 ALIO 공시 원문을 연결하세요. collected_at은 해당 판본의 수집일입니다."""


def register_tools(mcp: FastMCP, include_admin: bool = True,
                   include_questions: bool = True) -> None:
    """FastMCP 인스턴스에 도구를 등록한다.

    Args:
        mcp: 대상 FastMCP 서버.
        include_admin: True면 관리 도구(update, sync_from_alio)까지 등록(로컬 stdio용).
            False면 읽기 전용 도구만 등록(원격 HTTP 배포용) — 원격에서 아무나
            서버측 git pull·ALIO 크롤링을 유발하지 못하도록 관리 도구를 제외한다.
        include_questions: True면 find_questions(시험문제 검색)를 등록. 원격 공개
            배포에서는 출처 불명 questions.json을 노출하지 않도록 False로 둔다.
    """

    # 공개 도구는 서버에 구축된 규정 색인 안에서만 조회한다.
    # 표시 이름은 도구 title과 annotations.title 중 하나만 읽는 클라이언트가 있어 둘 다 넣는다.
    def lookup(title: str) -> dict:
        return {"title": title, "annotations": ToolAnnotations(
            title=title, readOnlyHint=True, destructiveHint=False, openWorldHint=False)}

    @mcp.tool(**lookup("KOICA 규정 검색"))
    def search_regulation(
        query: str,
        category: Optional[str] = None,
        source: Optional[str] = None,
        limit: int = 10,
        fuzzy: bool = False,
        include_attachments: bool = False,
        mode: Literal["hybrid", "keyword", "semantic"] = "hybrid",
    ) -> list[dict]:
        """KOICA 현행 규정을 조문 단위로 검색 — KOICA 사내 규정 질문의 첫 진입점.

        인사·복무·보수·승진·평정·징계·채용·직제·회계·계약·조달·감사·복리후생 및
        무상원조·국별협력·민관협력·글로벌연수 등 사업 규정 전반을 다룬다.
        예: "승진 가점", "육아휴직", "출장 여비 기준", "인사위원회 구성", "징계 절차".

        사용자의 문장을 그대로 넣기보다 규정에 쓰일 용어 2~4개로 줄이면 잘 찾는다.
        예: "증빙 서류를 안 내도 되는 경우가 있나요?" → "증빙서류 생략".
        첫 결과가 질문과 맞지 않으면 다른 용어나 상위 주제어로 바꿔 다시 검색한다.
        금액·비율·기한은 규정 본문이 아니라 시행세칙이나 별표에 있을 수 있다.
        snippet은 일부이므로 답하기 전에 get_article로 본문을 확인한다.

        Args:
            query: 검색어. 규정 용어 위주의 짧은 구가 좋다. 해외사무소 업무는 사무소와 사업 유형을 포함하면
                업무분장 연결을 구분할 수 있다(예: "해외사무소 다자협력사업 종료 보고").
            category: 규정 유형 필터 (규정/시행세칙/지침/기준/정관). 대부분은
                source(규정명)나 전문검색이 더 유용하며, 유형으로 좁힐 때만 사용.
            source: 규정명 부분일치 (예: "인사규정") — 가장 자주 쓰는 필터
            limit: 반환 결과 수 (기본 10)
            fuzzy: 음절 bi-gram 부분 매칭 활성화 (기본 False). 정확 매칭이
                없을 때 토큰을 2-gram으로 쪼개 부분 매칭 점수를 부여한다.
                "사례비"로 검색해 "사례금"이 본문에 있는 경우를 잡을 때 유용.
            include_attachments: 별표·별지도 검색 대상에 포함 (기본 False).
                행정처분 기준표·서식 등을 찾을 때만 켜세요. 일반 조문 검색에서는
                별표·별지가 결과 품질을 떨어뜨릴 수 있어 기본은 OFF.
            mode: 검색 방식. "hybrid"(기본)는 키워드 전문검색과 다국어 의미
                검색을 결합해 표현이 달라도 관련 조문을 찾는다. "keyword"는
                기존 정확·부분 문자열 검색만, "semantic"은 의미 검색만 사용.

        Returns:
            결과 배열. 항목의 type 필드로 "article"/"attachment" 구분.
            article: source/article/article_title/snippet/citation/score
            attachment: source/kind/label/title/snippet/citation/score
            duty_match가 있으면 AI가 검토한 업무분장 연결을 순위에 반영한 결과다.
            related_source는 규정 단위 참고이며, supporting은 보조 자료다.
            사무소 권한이나 전결 여부는 연결만으로 단정하지 말고 조문을 확인한다.
        """
        _usage.record("search_regulation", text=query)
        return ks.search(
            query,
            category=category,
            source=source,
            limit=limit,
            fuzzy=fuzzy,
            include_attachments=include_attachments,
            mode=mode,
        )

    @mcp.tool(**lookup("별표·별지 목록"))
    def list_attachments(
        source: Optional[str] = None,
        category: Optional[str] = None,
        kind: Optional[str] = None,
        include_deleted: bool = False,
    ) -> list[dict]:
        """규정의 별표·별지 목록 (행정처분 기준표, 서식 등).

        별표·별지는 본문 조문과 분리되어 별도 인덱싱됩니다. 기본 검색
        (search_regulation)은 본문 조문만 대상이며, 별표·별지를 함께 검색하려면
        search_regulation의 include_attachments=True 옵션을 사용하세요.

        Args:
            source: 규정명 부분일치 (예: "감사규정 시행세칙")
            category: 규정 유형 필터 (규정/시행세칙/지침/기준/정관)
            kind: "별표" 또는 "별지"로만 필터
            include_deleted: 본문에 <삭제 …> 메타가 있는 항목 포함 여부 (기본 False)
        """
        _usage.record("list_attachments")
        return ks.list_attachments(source=source, category=category, kind=kind, include_deleted=include_deleted)

    @mcp.tool(**lookup("별표·별지 본문 조회"))
    def get_attachment(source: str, label: str) -> list[dict]:
        """별표·별지 본문 전체 조회.

        Args:
            source: 규정명 부분일치 (예: "민관협력사업")
            label: 별표·별지 라벨. "[별표 1]", "별표 1", "1" 등 자유 형식.
                공백·괄호 무시하고 정규화 매칭됨.
        """
        _usage.record("get_attachment")
        return ks.get_attachment(source, label)

    @mcp.tool(**lookup("조문 본문 조회"))
    def get_article(source: str, article: str) -> list[dict]:
        """규정명·조문 번호로 조문 본문 전체 조회.

        Args:
            source: 규정명 부분일치 (예: "인사규정", "국별협력사업")
            article: 조문 번호 (예: "제11조", "11", "15의2", "제15조의2")

        Returns:
            매칭 조문 배열. body 필드에 전체 본문 포함. 0건이면 빈 배열.
        """
        _usage.record("get_article")
        return ks.get_article(source, article)

    @mcp.tool(**lookup("조문 인용 검증"))
    def verify_citation(text: str) -> list[dict]:
        """텍스트 안의 모든 '{규정명} 제N조' 인용을 인덱스로 교차검증.

        LLM이 지어낸 가짜 조문(환각)을 잡아낼 때 사용. 각 인용을
        ok / content_mismatch / not_found / unknown_source로 분류하고,
        not_found인 경우 해당 규정의 실제 조문 범위를 함께 안내.
        verification_scope는 규정명(source), 조문 존재(article), 제목 대조 포함
        (article_and_title) 중 하나다. ok여도 claim_verified는 null이며,
        인용 문장의 주장이나 실제 적용 여부는 조문 본문을 읽고 따로 판단한다.

        한 번에 텍스트 20,000자·인용 200건까지 검증한다. 이를 넘으면 앞부분만
        검증하고 마지막에 status="truncated" 항목으로 미검증 건수를 알리므로,
        긴 문서는 나눠서 여러 번 호출한다.

        Args:
            text: 검증할 한국어 텍스트 (여러 인용이 섞여 있어도 됨)
        """
        _usage.record("verify_citation", text=text)
        return ks.verify_citation(text)

    @mcp.tool(**lookup("조문 인용 관계 조회"))
    def find_references(source: str, article: str, limit: int = 20,
                        include_mermaid: bool = False) -> dict:
        """대상 조문의 정방향·역방향 인용 관계 그래프.

        - outgoing: 이 조문이 인용한 다른 조문 (cross_regulation / same_regulation / external)
        - incoming: 다른 조문이 이 조문을 인용한 곳

        KOICA 규정은 모법↔시행세칙↔지침이 촘촘히 얽혀 있어, 조문 하나를
        참조한 다음 어디로 가야 하는지 자동으로 알려줍니다.

        Args:
            source: 규정명 부분일치 (예: "직제규정")
            article: 조문 번호 (예: "제9조", "15의2")
            limit: 각 방향 최대 결과 수 (기본 20)
            include_mermaid: True면 반환값에 "mermaid"(flowchart 코드) 포함.
                claude.ai 등에서 인용망을 바로 시각화할 때 사용.

        Returns:
            status가 ok / ambiguous_source / not_found / invalid_article 중 하나. 조문을 찾지 못하면
            빈 그래프(outgoing·incoming 0건)로 반환합니다. 규정명이 여러 후보에 매칭되면
            ambiguous_source와 candidates를 반환하므로 정확한 규정명으로 다시 호출하세요.
        """
        _usage.record("find_references")
        return ks.find_references(source, article, limit=limit, include_mermaid=include_mermaid)

    @mcp.tool(**lookup("규정 개정일 비교"))
    def compliance_radar(source: Optional[str] = None) -> list[dict]:
        """규정 정비 레이더 — 시행세칙·지침이 모(母)규정 개정에 뒤처졌는지 점검.

        "모규정이 개정됐는데 시행세칙/지침은 아직 옛날 그대로 아닌가?"를 자동 탐지.
        각 하위 규정의 모규정을 이름 규칙/제1조 인용으로 찾아 개정일을 대조하고,
        모규정이 더 최근이면 정비 검토 대상(review_needed)으로 플래그합니다.
        "규정 정비할 것 있나", "개정 뒤처진 세칙 찾아줘" 등으로 요청 시 사용.

        Args:
            source: 특정 규정만 점검(부분일치). 생략 시 전체 정비 필요 목록.

        Returns:
            [{source, type, revision, parent, parent_revision, status, note}, …]
            status: review_needed(모규정이 더 최근) / ok / unknown
        """
        _usage.record("compliance_radar")
        return ks.compliance_radar(source=source)

    @mcp.tool(**lookup("수록 규정 목록"))
    def list_sources(category: Optional[str] = None) -> list[dict]:
        """인덱싱된 KOICA 현행 규정 목록.

        Args:
            category: 규정 유형만 보기 (규정/시행세칙/지침/기준/정관, 선택)

        Returns:
            [{"source": "인사규정", "category": "규정", "revision": "2026.06.12 개정",
              "article_count": 73}, …]
        """
        _usage.record("list_sources")
        arts = ks.load_index()
        by_src: dict[str, dict] = {}
        for a in arts:
            if category and a.category != category:
                continue
            key = a.source
            if key not in by_src:
                by_src[key] = {
                    "source": a.source,
                    "category": a.category,
                    **ks.source_metadata(a),
                    "article_count": 0,
                }
            by_src[key]["article_count"] += 1
        return sorted(by_src.values(), key=lambda x: (x["category"], x["source"]))

    # 주의: 사용량 조회 도구(usage_stats)는 공개 MCP 표면에 노출하지 않는다.
    # 집계(record)는 계속 하되, 조회는 소유자만 가능하도록 Fly 머신 안에서
    # stats_cli.py 를 fly ssh 로 실행해서만 읽는다(사용법은 stats_cli.py 참고).

    if include_questions:
        @mcp.tool()
        def find_questions(
            query: Optional[str] = None,
            question_id: Optional[str] = None,
            limit: int = 5,
        ) -> list[dict]:
            """KOICA 시험문제 데이터(280문항)에서 검색하고 근거 조문을 자동 연결.

            Args:
                query: 자연어 검색어 (id 미지정 시 사용)
                question_id: 특정 문항 ID (예: "set_law_1_q01")
                limit: 결과 수 (기본 5)

            Returns:
                문항 + 보기 + 정답 + 해설 + 근거 조문(자동 매핑된 본문 발췌).
            """
            _usage.record("find_questions", text=query)
            return ks.find_questions(query=query, question_id=question_id, limit=limit)

    if not include_admin:
        return

    @mcp.tool()
    def update() -> dict:
        """koica-reg-mcp 저장소를 최신으로 갱신합니다 (git pull + 인덱스 재빌드).

        사용자가 "도구 업데이트", "최신으로 받아줘" 같은 자연어로 요청할 때 호출합니다.

        동작:
            1) git pull --ff-only — 원격에서 최신 코드/데이터 받기
            2) python3 koica_search.py build — 인덱스 재빌드
            3) 변경 파일·조문 수 변화·OS별 재시작 안내 반환

        코드 파일(.py)이 바뀐 경우 Claude Desktop 재시작이 필요합니다. 데이터만
        바뀐 경우(규정 추가/갱신)는 재시작 없이 즉시 사용 가능합니다. 반환값의
        restart_required와 restart_instruction을 사용자에게 그대로 전달하세요.
        """
        _usage.record("update")
        return ks.self_update()

    @mcp.tool()
    def sync_from_alio(timeout_sec: int = 3600) -> dict:
        """ALIO(alio.go.kr)에서 KOICA 현행 규정을 직접 받아 최신으로 동기화.

        공공기관 경영정보 공개시스템의 KOICA 규정 목록(apbaId=C0146,
        reportFormRootNo=21110)을 조회 → 각 규정의 현행본(최신 개정본) 다운로드 →
        본문 추출 → 인덱스 재빌드까지 한 번에 수행합니다. 사용자가 "코이카 규정
        ALIO에서 최신으로 동기화해줘", "규정 새로 받아와" 처럼 요청할 때 호출합니다.

        주의:
          - 전 규정 다운로드·추출로 수 분이 걸립니다.
          - Node.js/npx가 필요합니다(문서 추출 kordoc 실행). 없으면 오류를 반환하니
            Node 설치 후 재시도하거나 터미널에서 `python3 alio_sync.py`를 실행하세요.
          - 데이터만 갱신되므로 클라이언트 재시작 없이 즉시 반영됩니다.

        Args:
            timeout_sec: 최대 대기 시간(초, 기본 3600). 초과 시 오류 반환.

        Returns:
            동기화 결과 요약(규정 수·조문 수, 실행 로그 tail).
        """
        _usage.record("sync_from_alio")
        from pathlib import Path

        script = Path(ks.ROOT) / "alio_sync.py"
        if not script.exists():
            return {"status": "error", "message": f"동기화 스크립트 없음: {script}"}
        try:
            proc = subprocess.run(
                [sys.executable, str(script)],
                cwd=str(ks.ROOT), capture_output=True, text=True, timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "message": f"{timeout_sec}초 내 완료되지 않았습니다. 터미널에서 "
                           "'python3 alio_sync.py'로 직접 실행해 주세요.",
            }

        out = (proc.stdout + "\n" + proc.stderr).strip()
        tail = "\n".join(out.splitlines()[-8:])
        lowered = out.lower()
        if "npx" in lowered and ("not found" in lowered or "enoent" in lowered or "command not found" in lowered):
            return {
                "status": "error",
                "message": "Node.js/npx가 필요합니다(kordoc 실행). Node를 설치한 뒤 다시 시도하세요.",
                "output_tail": tail,
            }
        if proc.returncode != 0:
            return {"status": "error", "message": "동기화 실패", "output_tail": tail}

        # 데이터만 바뀌었으므로 인메모리 인덱스 캐시만 무효화 → 재시작 불필요
        ks._INDEX_CACHE = None
        ks._ATTACHMENT_CACHE = None
        try:
            import semantic_search

            semantic_search.reset_caches()
        except Exception:
            # 키워드 전용 설치에서도 동기화 자체는 계속 성공해야 한다.
            pass
        arts = ks.load_index()
        return {
            "status": "ok",
            "restart_required": False,
            "source_count": len({a.source for a in arts}),
            "article_count": len(arts),
            "message": f"ALIO 최신 규정으로 동기화 완료 — {len({a.source for a in arts})}개 규정 / "
                       f"{len(arts)}개 조문. 재시작 없이 바로 사용할 수 있습니다.",
            "output_tail": tail,
        }


mcp = FastMCP("koica-reg", instructions=SERVER_INSTRUCTIONS)
register_tools(mcp, include_admin=True)


if __name__ == "__main__":
    mcp.run()
