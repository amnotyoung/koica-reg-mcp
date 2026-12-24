"""Duty-to-regulation retrieval evaluation derived from the reviewed regulation map.

Each case asks: given one duty from 직제규정 시행세칙 별표 4·5, does regulation search
surface the regulations a reviewer linked to that duty? Expected answers are the
authored links with their priority (먼저 확인 / 함께 확인 / 해당할 때).

The set is derived on every run from the current corpus and content_reviews.json, so
it never drifts from the map: links hidden as stale after a regulation changes drop
out of the set instead of becoming wrong answers.

    .venv/bin/python regulation_map/duty_eval.py                  # hybrid, all cases
    .venv/bin/python regulation_map/duty_eval.py --mode keyword --split dev
    .venv/bin/python regulation_map/duty_eval.py --export cases.json --report run.json

Tune on the ``dev`` split and quote ``test`` numbers. Any change that feeds these same
links into ranking (for example a relation boost) must be judged on ``test`` only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCHEMA_VERSION = 1
# The public MCP profile caps a query at 500 characters and a call at 10 results.
QUERY_MAX_CHARS = 500
CALL_LIMIT = 10
POOL_LIMIT = 50
GAINS = {"core": 3, "supporting": 2, "conditional": 1}
METRICS = {
    "core_top1": "첫 규정이 '먼저 확인' 규정",
    "core_in_call": "한 번 호출(10건)에 '먼저 확인' 규정 노출",
    "recall_call": "한 번 호출에 먼저·함께 확인 규정 노출",
    "recall10_pool": "후보 50건 기준 상위 10종 안의 먼저·함께 확인 규정",
    "ndcg10_pool": "후보 50건 기준 nDCG@10 (먼저 3·함께 2·해당할 때 1)",
}


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def split_for(query: str) -> str:
    """Stable half split by duty text, so a shared duty never lands in both halves."""
    return "dev" if hashlib.sha256(query.encode("utf-8")).digest()[0] % 2 == 0 else "test"


def derive(data: dict) -> dict:
    """Build evaluation cases from assembled map data (see build.assemble)."""
    groups: dict[str, list[tuple[dict, dict]]] = {}
    status_counts: dict[str, int] = {}
    for department in data["departments"]:
        for duty in department["duties"]:
            status = duty["review"]["status"]
            status_counts[status] = status_counts.get(status, 0) + 1
            # Only fully fresh reviews with links are answers; no_direct_basis has no
            # target, and a stale review would grade search against a partial set.
            if status != "partial" or not duty["links"]:
                continue
            groups.setdefault(normalize(duty["text"]), []).append((department, duty))

    cases, ambiguous = [], []
    for query, members in groups.items():
        answers = {tuple((link["source"], link["priority"]["level"]) for link in duty["links"])
                   for _, duty in members}
        if len(answers) > 1:
            # The same words mean different work in different sections; a text-only
            # query cannot be graded against one answer.
            ambiguous.append(sorted(f"{d['id']}#{t['id']}" for d, t in members))
            continue
        department, duty = members[0]
        cases.append({
            "id": f"{department['id']}#{duty['id']}",
            "scope": "overseas" if department.get("division") == "해외사무소" else "headquarters",
            "departments": sorted({d["id"] for d, _ in members}),
            "title": duty["title"],
            "query": query[:QUERY_MAX_CHARS],
            "split": split_for(query),
            "direct_mapping_status": duty["review"].get("direct_mapping_status"),
            "expected": [{"source": link["source"], "level": link["priority"]["level"],
                          "order": link["priority"]["order"]} for link in duty["links"]],
        })
    cases.sort(key=lambda case: case["id"])
    reviews = data["meta"]["reviews"]
    return {
        "schema_version": SCHEMA_VERSION,
        "derived_from": {
            "organization": data["meta"]["citation"],
            "organization_revision": data["meta"]["organization_revision"],
            "corpus_sha256": data["meta"]["corpus_sha256"],
            "reviews_sha256": hashlib.sha256(
                (ROOT / "regulation_map" / "content_reviews.json").read_bytes()).hexdigest(),
            "reviewed_at": reviews["reviewed_at"],
            "reviewer": reviews["reviewer"],
        },
        "policy": "정답은 AI가 업무분장과 조문을 읽고 작성한 업무별 연결과 확인 순서다. "
                  "기관의 공식 적용 판정이 아니며, 순서는 관련도 점수가 아니라 업무별 탐색 순서다.",
        "duty_status_counts": status_counts,
        "excluded_ambiguous": ambiguous,
        "cases": cases,
    }


def ranked_sources(results: list[dict]) -> list[str]:
    """Distinct regulations in the order their first article appears."""
    return list(dict.fromkeys(row["source"] for row in results))


def score_case(case: dict, call_sources: list[str], pool_sources: list[str]) -> dict:
    """Score one case. A metric is None when the case has nothing for it to find."""
    level = {item["source"]: item["level"] for item in case["expected"]}
    core = {source for source, lv in level.items() if lv == "core"}
    needed = {source for source, lv in level.items() if lv in ("core", "supporting")}
    call = set(call_sources)
    top10 = pool_sources[:10]
    dcg = sum(GAINS[level[s]] / math.log2(rank + 2) for rank, s in enumerate(top10) if s in level)
    ideal = sorted((GAINS[lv] for lv in level.values()), reverse=True)[:10]
    idcg = sum(gain / math.log2(rank + 2) for rank, gain in enumerate(ideal))
    return {
        "core_top1": (bool(call_sources) and call_sources[0] in core) if core else None,
        "core_in_call": len(core & call) / len(core) if core else None,
        "recall_call": len(needed & call) / len(needed) if needed else None,
        "recall10_pool": len(needed & set(top10)) / len(needed) if needed else None,
        "ndcg10_pool": dcg / idcg if idcg else None,
    }


def summarize(scored: list[dict]) -> dict:
    summary = {"cases": len(scored)}
    for metric in METRICS:
        values = [float(row["scores"][metric]) for row in scored if row["scores"][metric] is not None]
        summary[metric] = {"mean": sum(values) / len(values) if values else None, "n": len(values)}
    return summary


def evaluate(cases: list[dict], search, mode: str) -> list[dict]:
    scored = []
    for case in cases:
        call = search(case["query"], limit=CALL_LIMIT, mode=mode)
        pool = search(case["query"], limit=POOL_LIMIT, mode=mode)
        call_sources, pool_sources = ranked_sources(call), ranked_sources(pool)
        scored.append({"id": case["id"], "scope": case["scope"], "split": case["split"],
                       "query": case["query"], "expected": case["expected"],
                       "call_sources": call_sources, "pool_top10": pool_sources[:10],
                       "scores": score_case(case, call_sources, pool_sources)})
    return scored


def _print_table(groups: dict[str, dict]) -> None:
    names = list(groups)
    print(f"{'지표':<44}" + "".join(f"{name:>16}" for name in names))
    print(f"{'사례 수':<44}" + "".join(f"{groups[n]['cases']:>16}" for n in names))
    for metric, label in METRICS.items():
        cells = []
        for name in names:
            value = groups[name][metric]
            mean = "-" if value["mean"] is None else format(value["mean"], ".3f")
            cells.append(f"{mean} (n={value['n']})")
        print(f"{label:<44}" + "".join(f"{cell:>16}" for cell in cells))


def evaluation_index(bank, split, policy):
    from duty_search import DutyIndex
    if policy == "all":
        return bank
    if policy == "off":
        return DutyIndex([])
    return DutyIndex([row for row in bank.rows if split_for(normalize(row["text"])) != split])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="업무→규정 검색 평가")
    parser.add_argument("--mode", default="hybrid", choices=("hybrid", "keyword", "semantic"))
    parser.add_argument("--split", default="all", choices=("all", "dev", "test"))
    parser.add_argument("--links", choices=("crossfit", "off", "all"), default="crossfit",
                        help="crossfit: 반대 분할의 연결만 사용, off: 연결 끔, all: 등록 업무 재조회")
    parser.add_argument("--export", type=Path, help="평가 사례를 JSON으로 저장")
    parser.add_argument("--report", type=Path, help="사례별 결과를 JSON으로 저장")
    parser.add_argument("--misses", type=int, default=0, help="'먼저 확인' 규정을 놓친 사례 N개 출력")
    args = parser.parse_args(argv)

    from regulation_map.build import assemble
    evaluation = derive(assemble())
    cases = [c for c in evaluation["cases"] if args.split in ("all", c["split"])]
    if args.export:
        args.export.write_text(json.dumps(evaluation, ensure_ascii=False, indent=1), encoding="utf-8")

    import koica_search as ks
    started = time.monotonic()
    import duty_search
    from functools import partial

    # A duty's own review must not be used to predict its answer in crossfit.
    bank = (duty_search.load(ks.load_index(), ks.load_attachments())
            if args.links != "off" and args.mode == "hybrid" else duty_search.DutyIndex([]))
    scored = []
    for split in ("dev", "test"):
        subset = [c for c in cases if c["split"] == split]
        if not subset:
            continue
        index = evaluation_index(bank, split, args.links)
        scored.extend(evaluate(subset, partial(ks.search, duty_index=index), args.mode))
    modes = {row.get("search_mode") for row in ks.search(
        cases[0]["query"], limit=1, mode=args.mode, duty_index=duty_search.DutyIndex([]))}
    if args.mode != "keyword" and modes != {args.mode}:
        raise SystemExit(f"요청한 {args.mode} 대신 {modes} 모드로 검색했습니다. 의미 인덱스를 확인하세요.")

    scored.sort(key=lambda row: row["id"])
    groups = {"전체": summarize(scored)}
    for scope, label in (("headquarters", "본사·국내"), ("overseas", "해외사무소")):
        groups[label] = summarize([row for row in scored if row["scope"] == scope])
    print(f"업무→규정 검색 평가 · mode={args.mode} · links={args.links} · split={args.split} · "
          f"{time.monotonic() - started:.0f}초 · 검토일 {evaluation['derived_from']['reviewed_at']}")
    _print_table(groups)
    if evaluation["excluded_ambiguous"]:
        print(f"같은 문구에 정답이 갈려 제외: {evaluation['excluded_ambiguous']}")

    if args.misses:
        missed = [row for row in scored if row["scores"]["core_in_call"] == 0]
        print(f"\n한 번 호출에 '먼저 확인' 규정이 하나도 없는 사례 {len(missed)}개 중 {min(args.misses, len(missed))}개:")
        for row in missed[:args.misses]:
            core = [e["source"] for e in row["expected"] if e["level"] == "core"]
            print(f"- [{row['id']}] {row['query'][:70]}\n    정답: {core}\n    검색: {row['call_sources'][:5]}")

    if args.report:
        args.report.write_text(json.dumps({"mode": args.mode, "split": args.split, "links": args.links,
                                           "derived_from": evaluation["derived_from"],
                                           "summary": groups, "cases": scored},
                                          ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
