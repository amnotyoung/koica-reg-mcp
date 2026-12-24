"""Isolated, offline feature comparisons. Only workers patch retrieval functions."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import resource
from statistics import median
import subprocess
import sys
from unittest.mock import patch

from search_quality import (PROTOCOL, PROTOCOL_PATH, QUESTIONS, ROOT, article_sets,
                            duty_cases, heldout_index, measure)
from evaluate_semantic_quality import CASES
import duty_search
import koica_search as ks
import semantic_search as ss

PLAN = PROTOCOL["ablation"]
VARIANTS = PLAN["variants"]


@contextmanager
def switches(features):
    with ExitStack() as stack:
        if "aliases" not in features:
            stack.enter_context(patch.object(ss, "query_aliases", lambda _: []))
        if "rerank" not in features:
            stack.enter_context(patch.object(ks, "_rerank_hybrid", lambda ranked, *a, **kw: ranked))
        if "office" not in features:
            stack.enter_context(patch.object(duty_search, "OFFICE", re.compile(r"(?!)")))
            stack.enter_context(patch.object(duty_search, "PROGRAMS", {}))
        yield


def worker(variant, folder, repeat):
    features = VARIANTS[variant]
    cases = json.loads((folder / "cases.json").read_text(encoding="utf-8"))
    sets = article_sets(CASES)
    bank = heldout_index(cases) if "duties" in features else duty_search.DutyIndex([])
    with switches(features):
        # Exclude one-off model initialization from latency, but include it in peak RSS.
        ks.search("품질 평가 준비", mode=features[0], duty_index=bank)
        data, times = measure(sets, cases, features[0], bank)
        if "duties" in features:
            full = duty_search.load(ks.load_index(), ks.load_attachments())
            examples = [("사무소에서 프로젝트 사업 종료 보고", "국별협력사업 규정"),
                        ("사무소에서 다자협력사업 종료 보고", "국제기구사업 규정")]
            data["routing_probe"] = all(
                (m := full.match(q)) is not None and m[0]["links"][0][0] == source
                for q, source in examples
            ) and full.match("사업 종료 보고") is None
    data["p50_ms"] = median(times)
    data["p95_ms"] = sorted(times)[math.ceil(.95 * len(times)) - 1]
    data["peak_mib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1048576 if sys.platform == "darwin" else 1024)
    data["variant"] = variant
    data["repeat"] = repeat
    (folder / f"{variant}-{repeat}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def aggregate(runs):
    def metrics(r):
        counts = [sum(v["hits"][i] for v in r["articles"].values()) for i in range(3)]
        return {**dict(zip(("top1", "top3", "top10"), counts)), **r["duty"],
                **{key: r[key] for key in ("p50_ms", "p95_ms", "peak_mib")}}

    rows = [metrics(r) for r in runs]
    out = {k: median(row[k] for row in rows) for k in rows[0]}
    out["stable"] = all((r["articles"], r["duties"]) == (runs[0]["articles"], runs[0]["duties"])
                        for r in runs)
    out["routing_probe"] = runs[0].get("routing_probe")
    return out


def decision(full, reduced):
    d = {k: full[k] - reduced[k] for k in ("core_top1", "recall_call", "top3")}
    duty = [d["core_top1"], d["recall_call"]]
    better = max(duty) >= PLAN["duty_gain"] or d["top3"] >= PLAN["article_gain"]
    worse = min(duty) < -PLAN["duty_gain"] or d["top3"] < -PLAN["article_loss_tolerance"]
    if better and worse:
        return "review"
    if better:
        return "keep"
    if full["routing_probe"] and reduced["routing_probe"] is False:
        return "keep_for_routing"
    return "prefer_reduced"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--worker", choices=VARIANTS, help=argparse.SUPPRESS)
    p.add_argument("--repeat", type=int, help=argparse.SUPPRESS)
    args = p.parse_args()
    folder = args.out.resolve()
    if args.worker:
        worker(args.worker, folder, args.repeat)
        return
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cases.json").write_text(json.dumps(duty_cases(), ensure_ascii=False), encoding="utf-8")
    files = [PROTOCOL_PATH, QUESTIONS, Path(__file__), folder / "cases.json", ks.INDEX_PATH,
             ks.SEMANTIC_META_PATH, ks.SEMANTIC_VECTORS_PATH, duty_search.CATALOG,
             ROOT / "koica_search.py", ROOT / "semantic_search.py", ROOT / "duty_search.py",
             ROOT / "tests/search_quality.py", ROOT / "tests/evaluate_semantic_quality.py",
             ROOT / "regulation_map/duty_eval.py"]
    def hashes():
        return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    before = hashes()
    def run(pair):
        v, i = pair
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", v,
                        "--repeat", str(i), "--out", str(folder)], check=True,
                       env={**os.environ, "KOICA_SEMANTIC_THREADS":"1", "OMP_NUM_THREADS":"1",
                            "OPENBLAS_NUM_THREADS":"1", "PYTHONHASHSEED":str(i)})
        print(f"{v}-{i}", flush=True)
    repeats = range(1, PLAN["repeats"] + 1)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for i in repeats:
            order = list(VARIANTS)
            random.Random(i).shuffle(order)
            list(pool.map(run, [(v, i) for v in order]))
    if hashes() != before:
        raise RuntimeError("Evaluation inputs changed during the run")
    results = {v: aggregate([json.loads((folder / f"{v}-{i}.json").read_text(encoding="utf-8"))
                             for i in repeats]) for v in VARIANTS}
    decisions = {name: decision(results["G"], results[v]) for name, v in PLAN["remove_from_G"].items()}
    summary = dict(inputs=before, jobs=args.jobs, results=results, decisions=decisions)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(decisions)


if __name__ == "__main__":
    main()
