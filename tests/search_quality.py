"""Shared end-to-end scoring. No model calls in unit tests."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import koica_search as ks
import duty_search

HERE = Path(__file__).parent
PROTOCOL_PATH = HERE / "search_protocol.json"
QUESTIONS = HERE / "fixtures/search_questions.json"
PROTOCOL = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def article_sets(paraphrases):
    return {"paraphrase": paraphrases, **json.loads(QUESTIONS.read_text(encoding="utf-8"))}


def duty_cases():
    from regulation_map.build import assemble
    from regulation_map.duty_eval import derive

    data = derive(assemble())
    return [case for case in data["cases"] if case["split"] == "test"]


def heldout_index(cases):
    from regulation_map.duty_eval import evaluation_index

    index = evaluation_index(duty_search.load(ks.load_index(), ks.load_attachments()), "test", "crossfit")
    queries = {case["query"] for case in cases}
    if any(row["text"][:500] in queries for row in index.rows):
        raise ValueError("평가 업무가 검색용 연결에 포함됨")
    return index


def article_rank(rows, expected):
    return next((n for n, row in enumerate(rows, 1) if row["citation"] == expected
                 and not row["is_supplementary"]), 11)


def hits(ranks):
    return [sum(rank <= k for rank in ranks) for k in (1, 3, 10)]


def lookup_errors(questions):
    errors = []
    for _, expected in questions:
        source, number = expected.rsplit(" 제", 1)
        for token, wanted in [(number, [expected]), ("99999조", [])]:
            query = f"KOICA {source} {token} 본문을 보여줘."
            rows = ks.search(query)
            if [r["citation"] for r in rows] != wanted or any(r["is_supplementary"] for r in rows):
                errors.append(query)
    return errors


def measure(sets, cases, mode, index):
    latencies = []
    def search(query):
        start = time.perf_counter()
        rows = ks.search(query, limit=10, mode=mode, duty_index=index)
        latencies.append((time.perf_counter() - start) * 1000)
        if any(r["search_mode"] != mode for r in rows):
            raise RuntimeError(f"{mode} 검색 중 폴백 발생: {query}")
        return rows

    articles = {}
    for name, pairs in sets.items():
        ranks = []
        for query, target in pairs:
            ranks.append(article_rank(search(query), target))
        articles[name] = {"hits": hits(ranks), "ranks": ranks}

    report = {"articles": articles}
    if cases:
        from regulation_map.duty_eval import ranked_sources, score_case
        duties = []
        for case in cases:
            rows = search(case["query"])
            sources = ranked_sources(rows)
            scores = score_case(case, sources, [])
            mapped = {e["source"] for e in case["expected"]}
            duties.append(dict(id=case["id"], scope=case["scope"], sources=sources,
                               unlisted=sum(r["source"] not in mapped for r in rows),
                               returned=len(rows), core_top1=scores["core_top1"],
                               core_in_call=scores["core_in_call"], recall_call=scores["recall_call"]))
        report["duties"] = duties
        report["duty"] = summarize(duties)
    return report, latencies


def summarize(rows):
    summary = {"cases": len(rows)}
    for key in ("core_top1", "core_in_call", "recall_call"):
        samples = [row[key] for row in rows if row[key] is not None]
        summary[key] = sum(samples) / len(samples) if samples else 0.0
        summary[key + "_n"] = len(samples)
    summary["no_core"] = sum(r["core_in_call"] == 0 for r in rows)
    count = sum(r["returned"] for r in rows)
    summary["unlisted_share"] = sum(r["unlisted"] for r in rows) / count if count else None
    return summary


def failures(report, require_duty):
    gates = PROTOCOL["gates"]
    errors = []
    for name in ("paraphrase", "general"):
        for k, value, floor in zip((1, 3, 10), report["articles"][name]["hits"], gates[name], strict=True):
            if value < floor:
                errors.append(f"{name} Top{k} {value} < {floor}")
    errors.extend(f"조문 직접 조회 오류 {q}" for q in report["lookup_errors"])
    if require_duty:
        for key, floor in gates["duty"].items():
            metric = {"core_n": "core_top1_n", "needed_n": "recall_call_n"}.get(key, key)
            value = report.get("duty", {}).get(metric, 0)
            if value < floor:
                errors.append(f"{key} {value:.4f} < {floor}")
    return errors


def check_quality(paraphrases):
    parser = argparse.ArgumentParser()
    parser.add_argument("--duties", action="store_true", help="Also require held-out duties (host CI).")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    cases = duty_cases() if args.duties else []
    index = heldout_index(cases) if args.duties else None
    sets = article_sets(paraphrases)
    report, _ = measure(sets, cases, "hybrid", index)
    report["lookup_errors"] = lookup_errors(sets["general"])
    report["protocol_sha256"] = hashlib.sha256(PROTOCOL_PATH.read_bytes()).hexdigest()
    report["errors"] = failures(report, args.duties)
    for name, item in report["articles"].items():
        print(name, "Top1/3/10", item["hits"], "/", len(item["ranks"]))
        for rank, (query, expected) in zip(item["ranks"], sets[name]):
            if rank > 3:
                print(f"  {'MISS' if rank > 10 else rank} {query} → {expected}")
    print("직접 조회 오류", len(report["lookup_errors"]), "/", 2 * len(sets["general"]))
    if args.duties:
        print(report.get("duty"))
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if report["errors"]:
        raise SystemExit("\n".join(report["errors"]))
