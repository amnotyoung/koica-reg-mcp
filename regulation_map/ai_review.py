"""Ask Claude to re-review links whose cited regulation text changed; apply only validated edits.

`refresh_snapshots.py`가 판본 표기만 옮길 수 있는 규정을 처리한 뒤에도, 인용하거나 읽은 조문의
본문이 바뀐 규정은 '재검토 필요'로 남습니다. 이 스크립트는 그중 아래 조건을 만족하는 규정만
Claude에게 재검토를 맡깁니다.

- 첫 줄의 개정 표기와 검토 당시 원문(git 기록)이 있어 옛/새 본문을 나란히 보여 줄 수 있다.
- 직제규정 시행세칙이 아니고, '직접 근거 없음' 검토가 탐색한 규정도 아니다.
- 그 규정을 근거로 쓰는 연결이 재검토가 필요한 다른 규정에 기대지 않는다.

Claude의 답은 형식이 정해진 수정안(연결 유지·제거·사람 판단 필요, 인용문, 연결 이유·조건, 확인 순서
이유)입니다. 인용문이 새 본문에 그대로 있는지, 조문이 검토 범위 안인지, 모든 업무의 이유를 썼는지를
코드가 확인하고, 해시·개정 표기·조문 제목은 코드가 새 원문에서 계산합니다. 하나라도 어긋나거나
'사람 판단 필요'가 있으면 그 규정은 고치지 않고 재검토 목록에 남깁니다. 검토자 표기
("AI 내용검토 · 기관 검토 전")는 바꾸지 않습니다.

Claude 호출은 헤드리스 Claude Code(`claude -p`, 구조화된 출력)로 하며, 인증은 Claude 구독 토큰
`CLAUDE_CODE_OAUTH_TOKEN`(`claude setup-token`으로 발급, 유효기간 1년)이 기본입니다. 토큰이 없을 때만
ANTHROPIC_API_KEY를 씁니다. 인증이 거부되면 종료 코드 3으로 끝나고 남은 규정은 호출하지 않습니다.

    CLAUDE_CODE_OAUTH_TOKEN=... python3 regulation_map/ai_review.py --markdown out.md --json out.json
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from regulation_map.build import parse_departments, parse_overseas_offices  # noqa: E402
from regulation_map.refresh_snapshots import (  # noqa: E402
    CATALOG, article_key, git_baseline, refresh, regulation_files, review_dependencies, review_status)
from regulation_map.reviews import digest  # noqa: E402

MODEL = "claude-opus-5-5"
MAX_QUOTE = 200

SYSTEM = """당신은 KOICA 내부 규정과 부서 업무분장을 잇는 '내용검토' 기록을 재검토합니다. 규정이 개정되어 연결의 근거 조문 본문이 바뀌었습니다. 연결(link)마다 새 본문을 근거로 판단해 정해진 형식으로 답합니다.

판단
- keep: 새 본문이 여전히 이 업무와 연결의 역할을 뒷받침한다.
- remove: 새 본문이 더 이상 연결을 뒷받침하지 않는다.
- needs_human: 새 본문만으로 정할 수 없거나 판단이 불확실하다. 애매하면 needs_human을 고릅니다.

작성 원칙
- 근거는 제공된 새 조문 본문뿐입니다. 제공되지 않은 조문, 외부 법령, 일반 지식으로 연결을 보강하지 않습니다.
- 인용문(quote)은 새 본문에서 그대로 복사한 연속된 문자열입니다. 띄어쓰기와 문장부호까지 같아야 하고, "<개정 2026.11.20.>" 같은 개정 표기는 넣지 않습니다. 한 문장 이내로 짧게 고릅니다.
- 인용 조문은 '읽은 조문' 목록 안에서만 고릅니다.
- 바뀐 내용(용어 변경, 호·항 신설·삭제 등)이 역할·연결 이유·적용 조건·확인 순서 이유에 영향을 주면 반영하고, 영향이 없는 문구는 기존 문구를 그대로 둡니다. 적용 범위를 넓혀 쓰지 않습니다.
- 확인 순서 이유에는 실제로 있는 조문 번호만 씁니다.
- 업무 검토범위(scope)는 용어가 바뀌어 고쳐야 할 때만 새 문장을 쓰고, 아니면 빈 문자열로 둡니다.
- 문체는 기존 기록과 같은 한국어 간결체입니다. 과장하지 않습니다.
- change_summary에는 무엇이 바뀌었고 왜 그렇게 판단했는지 한두 문장으로 씁니다."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["links"],
    "properties": {"links": {"type": "array", "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["link_id", "decision", "role", "rationale", "condition", "evidence",
                     "priority_reasons", "duty_scopes", "change_summary"],
        "properties": {
            "link_id": {"type": "string"},
            "decision": {"type": "string", "enum": ["keep", "remove", "needs_human"]},
            "role": {"type": "string"},
            "rationale": {"type": "string"},
            "condition": {"type": "string"},
            "evidence": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["article", "quote"],
                "properties": {"article": {"type": "string"}, "quote": {"type": "string"}}}},
            "priority_reasons": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["department", "duty_id", "reason"],
                "properties": {"department": {"type": "string"}, "duty_id": {"type": "string"},
                               "reason": {"type": "string"}}}},
            "duty_scopes": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["department", "duty_id", "scope"],
                "properties": {"department": {"type": "string"}, "duty_id": {"type": "string"},
                               "scope": {"type": "string"}}}},
            "change_summary": {"type": "string"},
        }}}},
}


class ReviewRejected(ValueError):
    """The proposal cannot be applied without a person; the source stays on the review list."""


def eligible_sources(catalog, report, current, baselines):
    """Changed sources whose links an AI may re-review, with why the others are left to people."""
    org = catalog["organization_source"]
    gap_sources = {s for r in catalog["duty_reviews"] if not r["link_ids"] for s in r.get("searched_sources", [])}
    pending = {r["source"] for r in report["review_needed"]}
    chosen, skipped = [], {}
    for entry in report["review_needed"]:
        name = entry["source"]
        now, before = current.get(name), baselines.get(name)
        snapshot = catalog["source_snapshots"][name]
        if name == org:
            skipped[name] = "업무분장 원문(직제규정 시행세칙) 변경은 사람이 검토합니다."
        elif name in gap_sources:
            skipped[name] = "'직접 근거 없음'으로 검토한 업무가 탐색한 규정이라 사람이 검토합니다."
        elif now is None or not now.revision:
            skipped[name] = "현재 원문이나 개정 표기를 읽지 못했습니다."
        elif before is None or digest(before.text) != snapshot["sha256"]:
            skipped[name] = "검토 당시 원문을 찾지 못해 옛/새 본문을 비교할 수 없습니다."
        else:
            others = {s for link in links_using(catalog, name).values()
                      for s in {link["source"]} | {e["source"] for e in link["evidence"]}} - {name}
            if others & pending:
                skipped[name] = "같은 연결이 재검토가 필요한 다른 규정에도 기대고 있습니다."
            else:
                chosen.append(name)
    return chosen, skipped


def links_using(catalog, source):
    return {key: link for key, link in catalog["links"].items()
            if link["source"] == source or any(e["source"] == source for e in link["evidence"])}


def duties_using(catalog, link_id, tasks):
    out = []
    for review in catalog["duty_reviews"]:
        if link_id in review["link_ids"]:
            task = tasks.get((review["department"], review["duty_id"]), {})
            out.append({"department": review["department"], "duty_id": review["duty_id"],
                        "duty_text": task.get("text", ""), "scope": review["scope"],
                        "priority": review["priorities"][link_id]})
    return out


def build_prompt(catalog, source, now, before, tasks):
    """Everything the reviewer needs, and nothing else: duties, the links, old and new bodies."""
    snapshot = catalog["source_snapshots"][source]
    articles = []
    for article in sorted(set(snapshot["read_articles"]), key=article_key):
        old = [{"title": t, "body": b} for t, b in before.articles.get(article, [])]
        new = [{"title": t, "body": b} for t, b in now.articles.get(article, [])]
        articles.append({"article": article, "changed": before.bodies(article) != now.bodies(article),
                         "old": old, "new": new})
    links = []
    for key, link in links_using(catalog, source).items():
        links.append({"link_id": key, "target_regulation": link["source"], "role": link["role"],
                      "rationale": link["rationale"], "condition": link["condition"],
                      "relation_basis": link.get("relation_basis"),
                      "evidence": [{k: e[k] for k in ("source", "article", "title", "quote")} for e in link["evidence"]],
                      "duties": duties_using(catalog, key, tasks)})
    payload = {"regulation": source, "old_revision": snapshot["revision"], "new_revision": now.revision,
               "read_articles": articles, "links": links}
    return ("아래 규정이 개정되었습니다. 'read_articles'는 기존 검토에서 읽은 조문의 옛/새 본문이고 "
            "'changed'가 true인 조문이 바뀌었습니다. 각 link에 대해 판단해 주세요. evidence에는 이 규정"
            f"({source})의 인용만 씁니다. 다른 규정의 인용은 그대로 유지됩니다.\n\n"
            + json.dumps(payload, ensure_ascii=False, indent=1))


def apply_proposal(catalog, source, now, proposal, tasks):
    """Apply one source's proposal to a copy of the catalog, or raise ReviewRejected."""
    catalog = deepcopy(catalog)
    snapshot = catalog["source_snapshots"][source]
    targets = links_using(catalog, source)
    answers = {p["link_id"]: p for p in proposal["links"]}
    if set(answers) != set(targets) or len(answers) != len(proposal["links"]):
        raise ReviewRejected("수정안의 연결 목록이 재검토 대상과 다릅니다.")
    changes = []
    for key, answer in answers.items():
        link = catalog["links"][key]
        duties = {(d["department"], d["duty_id"]) for d in duties_using(catalog, key, tasks)}
        if answer["decision"] == "needs_human":
            raise ReviewRejected(f"{key}: 사람 판단이 필요하다고 답했습니다. {answer['change_summary']}")
        if answer["decision"] == "remove":
            for review in catalog["duty_reviews"]:
                if key in review["link_ids"]:
                    review["link_ids"].remove(key)
                    review["priorities"].pop(key)
                    if not review["link_ids"]:
                        raise ReviewRejected(f"{key}: 제거하면 {review['department']} {review['duty_id']}에 연결이 남지 않습니다.")
            del catalog["links"][key]
            catalog["relation_reviews"] = [r for r in catalog.get("relation_reviews", []) if r["link_id"] != key]
            changes.append({"link_id": key, "decision": "remove", "summary": answer["change_summary"].strip(),
                            "duties": sorted(duties), "old_quotes": [], "new_quotes": []})
            continue
        for field in ("role", "rationale", "condition", "change_summary"):
            if not answer[field].strip():
                raise ReviewRejected(f"{key}: {field}가 비어 있습니다.")
        evidence = []
        for item in answer["evidence"]:
            article, quote = item["article"], item["quote"].strip()
            if article not in snapshot["read_articles"]:
                raise ReviewRejected(f"{key}: {article}은 기존 검토에서 읽은 조문이 아닙니다.")
            if not quote or len(quote) > MAX_QUOTE:
                raise ReviewRejected(f"{key}: {article} 인용문 길이가 맞지 않습니다.")
            body = next(((t, b) for t, b in now.articles.get(article, []) if quote in b), None)
            if body is None:
                raise ReviewRejected(f"{key}: {article}의 새 본문에 인용문이 그대로 없습니다.")
            evidence.append({"source": source, "article": article, "title": body[0], "revision": now.revision,
                             "quote": quote, "body_sha256": digest(body[1])})
        if not evidence and link["source"] == source:
            raise ReviewRejected(f"{key}: 대상 규정의 근거 인용이 없습니다.")
        reasons = {(r["department"], r["duty_id"]): r["reason"].strip() for r in answer["priority_reasons"]}
        if set(reasons) != duties or not all(reasons.values()):
            raise ReviewRejected(f"{key}: 모든 업무의 확인 순서 이유를 쓰지 않았습니다.")
        old_quotes = [(e["article"], e["quote"]) for e in link["evidence"] if e["source"] == source]
        position = next(i for i, e in enumerate(link["evidence"]) if e["source"] == source) \
            if old_quotes else len(link["evidence"])
        kept = [e for e in link["evidence"] if e["source"] != source]
        link["evidence"] = kept[:position] + evidence + kept[position:]
        link.update(role=answer["role"].strip(), rationale=answer["rationale"].strip(),
                    condition=answer["condition"].strip())
        scopes = {(s["department"], s["duty_id"]): s["scope"].strip() for s in answer["duty_scopes"]}
        for review in catalog["duty_reviews"]:
            pair = (review["department"], review["duty_id"])
            if pair in duties:
                review["priorities"][key]["reason"] = reasons[pair]
                if scopes.get(pair):
                    review["scope"] = scopes[pair]
        changes.append({"link_id": key, "decision": "keep", "summary": answer["change_summary"].strip(),
                        "duties": sorted(duties), "old_quotes": old_quotes,
                        "new_quotes": [(e["article"], e["quote"]) for e in evidence]})
    snapshot["sha256"] = digest(now.text)
    snapshot["revision"] = now.revision
    return catalog, changes


class AuthFailed(RuntimeError):
    """The Claude credential was rejected; no later source can succeed either."""


AUTH_HELP = "토큰 만료 또는 무효, `claude setup-token`으로 재발급 필요"


def claude_env(environ=None):
    """구독 토큰이 기본이다. `claude -p`는 ANTHROPIC_API_KEY가 있으면 그것을 먼저 쓰므로, 토큰이 있으면 키를 뺀다."""
    env = dict(os.environ if environ is None else environ)
    if env.get("CLAUDE_CODE_OAUTH_TOKEN"):
        env.pop("ANTHROPIC_API_KEY", None)
    return env


def claude_command():
    # 도구·MCP를 모두 끄고 판단만 받는다. --bare는 CLAUDE_CODE_OAUTH_TOKEN을 읽지 않으므로 쓰지 않는다.
    return [os.environ.get("CLAUDE_CLI", "claude"), "-p",
            "--output-format", "json", "--json-schema", json.dumps(SCHEMA, ensure_ascii=False),
            "--system-prompt", SYSTEM, "--model", MODEL, "--effort", "high",
            "--tools", "", "--strict-mcp-config", "--no-session-persistence"]


def ask_claude(prompt, run=subprocess.run):
    """One headless Claude Code run with structured output; anything but a validated answer is a rejection."""
    with tempfile.TemporaryDirectory() as cwd:  # 저장소의 CLAUDE.md·AGENTS.md를 읽지 않게 빈 폴더에서 실행
        done = run(claude_command(), input=prompt, capture_output=True, text=True,
                   env=claude_env(), cwd=cwd, timeout=1800)
    try:
        output = json.loads(done.stdout)
    except (json.JSONDecodeError, TypeError):
        detail = (done.stderr or done.stdout or "").strip()[:300]
        if re.search(r"authenticat|not logged in|/login|oauth|401", detail, re.I):
            raise AuthFailed(f"{AUTH_HELP} ({detail})") from None
        raise ReviewRejected(f"Claude Code 출력을 읽지 못했습니다(exit {done.returncode}): {detail}") from None
    if output.get("is_error"):
        detail = str(output.get("result", ""))[:300]
        if output.get("api_error_status") in (401, 403) or output.get("api_error_type") in (
                "authentication_error", "permission_error"):
            raise AuthFailed(f"{AUTH_HELP} ({detail})")
        raise ReviewRejected(f"Claude Code 실행이 실패했습니다: {detail}")
    if not isinstance(output.get("structured_output"), dict):
        # 거절하거나 형식에 맞는 답을 끝내지 못하면 structured_output이 없다.
        raise ReviewRejected("형식에 맞는 답을 받지 못했습니다(거절 또는 미완료).")
    model = next(iter(output.get("modelUsage") or {}), MODEL)
    return output["structured_output"], model


def markdown(applied, failed, skipped, model):
    lines = ["## 규정 지도 AI 재검토", "",
             f"ALIO 동기화로 근거 조문의 본문이 바뀐 연결을 AI({model})가 새 본문과 대조해 고쳤습니다. "
             "검토자 표기는 'AI 내용검토 · 기관 검토 전'을 유지합니다. 테스트는 형식(인용문이 새 본문에 있는지, "
             "조문 번호, 해시)만 확인하므로, 병합 전에 아래 판단이 원문과 맞는지 사람이 확인해 주세요."]
    for item in applied:
        lines += ["", f"### {item['source']} ({item['from_revision']} → {item['to_revision']})"]
        for change in item["changes"]:
            verdict = "연결 유지" if change["decision"] == "keep" else "연결 제거"
            duties = ", ".join(f"{d} {i}" for d, i in change["duties"])
            lines += ["", f"- **{change['link_id']}** · {verdict} · {duties}", f"  - 판단: {change['summary']}"]
            if change["old_quotes"] != change["new_quotes"]:
                quote = lambda pairs: " · ".join(f"{a} \"{q}\"" for a, q in pairs) or "없음"  # noqa: E731
                lines.append(f"  - 인용: {quote(change['old_quotes'])} → {quote(change['new_quotes'])}")
    if failed or skipped:
        lines += ["", "### AI가 고치지 않은 규정", ""]
        lines += [f"- {name}: {reason}" for name, reason in {**skipped, **failed}.items()]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--markdown", type=Path, help="PR 본문으로 쓸 보고서 경로")
    parser.add_argument("--json", type=Path, help="기계가 읽을 결과 경로")
    args = parser.parse_args(argv)

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    files = regulation_files()
    current = {name: source for name, (_, source) in files.items()}
    baselines = {name: git_baseline(files[name][0], snap["sha256"])
                 for name, snap in catalog["source_snapshots"].items()
                 if name in files and digest(files[name][1].text) != snap["sha256"]}
    org_text = current[catalog["organization_source"]].text
    departments = parse_departments(org_text) + parse_overseas_offices(org_text)
    tasks = {(d["id"], t["id"]): t for d in departments for t in d["duties"]}
    catalog, report = refresh(catalog, current, baselines, departments)
    chosen, skipped = eligible_sources(catalog, report, current, baselines)

    applied, failed, model = [], {}, MODEL
    for name in chosen:
        prompt = build_prompt(catalog, name, current[name], baselines[name], tasks)
        try:
            proposal, model = ask_claude(prompt)
            updated, changes = apply_proposal(catalog, name, current[name], proposal, tasks)
        except AuthFailed as error:
            # 인증 실패는 다른 실패와 구분해 알리고, 이미 만든 수정안도 쓰지 않는다.
            print(f"::error title=규정 지도 AI 재검토 인증 실패::{error}", file=sys.stderr)
            if args.json:
                args.json.write_text(json.dumps({"auth_failed": str(error)}, ensure_ascii=False, indent=2) + "\n",
                                     encoding="utf-8")
            return 3
        except ReviewRejected as error:
            failed[name] = str(error)
            continue
        applied.append({"source": name, "from_revision": catalog["source_snapshots"][name]["revision"],
                        "to_revision": current[name].revision, "changes": changes})
        catalog = updated

    result = {"applied": [a["source"] for a in applied], "failed": failed, "skipped": skipped}
    if applied:
        # The gate: every duty the AI touched must now be fresh under the same rules the map uses.
        _, stale = review_status(catalog, files)
        touched = {(d, i) for a in applied for c in a["changes"] for d, i in c["duties"]}
        still = sorted(f"{s['department']} {s['duty_id']}" for s in stale if (s["department"], s["duty_id"]) in touched)
        if still:
            print("AI 수정안을 적용해도 재검토 필요로 남는 업무: " + ", ".join(still), file=sys.stderr)
            return 1
        CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["stale_after"] = len(stale)
    text = markdown(applied, failed, skipped, model)
    print(text, end="")
    if args.markdown:
        args.markdown.write_text(text, encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
