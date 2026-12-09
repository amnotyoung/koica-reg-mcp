"""Carry review snapshots across an ALIO revision only when what was read is unchanged.

ALIO 동기화로 규정 파일이 바뀌면 content_reviews.json의 원문 해시가 어긋나고, 그 규정에
기대는 업무는 지도에서 '재검토 필요'가 됩니다. 이 스크립트는 바뀐 규정마다 아래 조건을 모두
만족할 때만 판본 표기를 기계적으로 갱신합니다.

- 파일 첫 줄 ``# 제목 (YYYY.MM.DD 개정)``에서 개정 표기를 읽을 수 있다.
- 근거로 인용한 조문의 본문이 검토 당시(``body_sha256``)와 바이트 단위로 같다.
- 검토 때 읽은 조문(``read_articles``)의 본문이 검토 당시 원문과 같다.
  검토 당시 원문은 git 기록에서 해시가 같은 판본을 찾아 대조하며, 찾지 못하면 갱신하지 않는다.
- '직접 근거 없음'으로 검토한 업무가 탐색한 규정이면 본칙 전체가 같다(조문 신설·삭제 포함).
- 직제규정 시행세칙이면 검토한 모든 업무의 업무분장 본문이 같다.

갱신 대상은 snapshot의 sha256·revision과 해당 규정 근거의 revision·title뿐입니다. 연결·우선순위·
인용문 같은 내용 판단은 바꾸지 않으며, 조건을 하나라도 어기면 아무것도 고치지 않고 재검토 목록에
남깁니다. 인용문이 그대로 남아 있어도 본문이 바뀌었다면 자동으로 갱신하지 않습니다.

    python3 regulation_map/refresh_snapshots.py           # 점검만
    python3 regulation_map/refresh_snapshots.py --write   # 기계적 갱신을 저장
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import koica_search as ks  # noqa: E402
from regulation_map.build import build_relations, parse_departments, parse_overseas_offices  # noqa: E402
from regulation_map.reviews import apply_reviews, digest, load_delegation  # noqa: E402

CATALOG = Path(__file__).with_name("content_reviews.json")
HEADER = re.compile(r"^# (.+?) \((\d{4}\.\d{2}\.\d{2} 개정)\)\s*$")


@dataclass
class SourceText:
    """One regulation file: raw text (the hash basis), revision and main-provision bodies."""
    text: str
    revision: str = ""
    articles: dict = field(default_factory=dict)  # "제4조" -> [(title, body), ...]

    def bodies(self, article):
        return sorted(body for _, body in self.articles.get(article, []))


def read_source(path, text=None):
    """Return (name, SourceText) for a regulation file or for an earlier text of it."""
    raw = path.read_text(encoding="utf-8") if text is None else text
    first = unicodedata.normalize("NFC", raw.split("\n", 1)[0])
    header = HEADER.match(first)
    parsed, _ = ks.parse_md(path, path.stem.split("_", 1)[0], text=raw)
    name = parsed[0].source if parsed else (header.group(1) if header else path.stem.split("_", 1)[-1])
    articles = {}
    for a in parsed:
        if a.is_supplementary:
            continue
        entry = (a.article_title, a.body)
        if entry not in articles.setdefault(a.article, []):
            articles[a.article].append(entry)
    return name, SourceText(raw, header.group(2) if header else "", articles)


def article_key(article):
    return [int(n) for n in re.findall(r"\d+", article)] or [0]


def review_dependencies(review, catalog):
    """Sources whose snapshot decides whether a duty review is fresh (as apply_reviews does)."""
    names = {catalog["organization_source"]}
    for link_id in review["link_ids"]:
        link = catalog["links"][link_id]
        names.add(link["source"])
        names.update(e["source"] for e in link["evidence"])
    if not review["link_ids"]:
        names.update(review.get("searched_sources", []))
    return names


def source_changes(name, snapshot, now, before, evidence, gap_source, org_reviews, tasks):
    """List why a changed source cannot be carried forward; an empty list means it can."""
    if now is None:
        return ["저장소에 규정 파일이 없습니다."]
    reasons = []
    if not now.revision:
        reasons.append("파일 첫 줄에서 개정 표기(YYYY.MM.DD 개정)를 읽지 못했습니다.")
    flagged = set()
    for e in sorted(evidence, key=lambda e: article_key(e["article"])):
        if e["article"] in flagged:
            continue
        bodies = now.bodies(e["article"])
        if any(digest(body) == e["body_sha256"] for body in bodies):
            continue
        flagged.add(e["article"])
        if not bodies:
            reasons.append(f"인용 조문 {e['article']} — 현재 원문에 없음")
        elif any(e["quote"] in body for body in bodies):
            reasons.append(f"인용 조문 {e['article']} — 본문 변경, 인용문은 남아 있음")
        else:
            reasons.append(f"인용 조문 {e['article']} — 본문 변경, 인용문 없음")
    if before is None or digest(before.text) != snapshot["sha256"]:
        reasons.append("검토 당시 원문을 git 기록에서 찾지 못해 읽은 조문을 대조할 수 없습니다.")
    else:
        scope = set(snapshot["read_articles"])
        if gap_source:
            scope |= set(before.articles) | set(now.articles)
        for article in sorted(scope - flagged, key=article_key):
            old, new = before.bodies(article), now.bodies(article)
            if old == new:
                continue
            label = "읽은 조문" if article in snapshot["read_articles"] else "탐색 범위 조문"
            state = "신설" if not old else "현재 원문에 없음" if not new else "본문 변경"
            reasons.append(f"{label} {article} — {state}")
    for review in org_reviews:
        task = tasks.get((review["department"], review["duty_id"]))
        if task is None:
            reasons.append(f"업무분장 {review['department']} {review['duty_id']} — 현재 원문에 없음")
        elif digest(task["text"]) != review["duty_sha256"]:
            reasons.append(f"업무분장 {review['department']} {review['duty_id']} — 본문 변경")
    return reasons


def refresh(catalog, current, baselines, departments):
    """Return (refreshed catalog, report) without changing the given catalog.

    current: {name: SourceText} for the files now in the repository.
    baselines: {name: SourceText} for the text each snapshot was reviewed against, when found.
    departments: parsed duties of the current organization source.
    """
    catalog = deepcopy(catalog)
    snapshots = catalog["source_snapshots"]
    org = catalog["organization_source"]
    evidence = {}
    for link in catalog["links"].values():
        for e in link["evidence"]:
            evidence.setdefault(e["source"], []).append(e)
    gap_sources = {s for r in catalog["duty_reviews"] if not r["link_ids"] for s in r.get("searched_sources", [])}
    tasks = {(d["id"], t["id"]): t for d in departments for t in d["duties"]}
    refreshed, review_needed = [], []
    for name, snapshot in snapshots.items():
        now = current.get(name)
        if now is not None and digest(now.text) == snapshot["sha256"]:
            continue
        reasons = source_changes(name, snapshot, now, baselines.get(name), evidence.get(name, []),
                                 name in gap_sources, catalog["duty_reviews"] if name == org else [], tasks)
        entry = {"source": name, "from_revision": snapshot["revision"],
                 "to_revision": now.revision if now else ""}
        if reasons:
            duties = []
            for review in catalog["duty_reviews"]:
                if name in review_dependencies(review, catalog):
                    task = tasks.get((review["department"], review["duty_id"]))
                    duties.append({"department": review["department"], "duty_id": review["duty_id"],
                                   "title": task["title"] if task else ""})
            review_needed.append({**entry, "reasons": reasons, "duties": duties})
            continue
        snapshot["sha256"] = digest(now.text)
        snapshot["revision"] = now.revision
        for e in evidence.get(name, []):
            e["revision"] = now.revision
            e["title"] = next(title for title, body in now.articles[e["article"]]
                              if digest(body) == e["body_sha256"])
        refreshed.append({**entry, "read_articles": len(snapshot["read_articles"]),
                          "cited_articles": len({e["article"] for e in evidence.get(name, [])})})
    return catalog, {"refreshed": refreshed, "review_needed": review_needed}


def regulation_files():
    files = {}
    for path in sorted(ks.DATA_DIR.glob("*.md")):
        if path.name in ks.CATEGORY_AGGREGATE_FILES or "_" not in path.stem:
            continue
        name, source = read_source(path)
        files[name] = (path, source)
    return files


def git_baseline(path, sha256, limit=200):
    """Find the committed text of path whose hash equals the snapshot, newest first."""
    rel = path.relative_to(ROOT).as_posix()
    try:
        commits = subprocess.run(["git", "-C", str(ROOT), "rev-list", f"--max-count={limit}", "HEAD", "--", rel],
                                 capture_output=True, text=True, check=True).stdout.split()
        for commit in commits:
            shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{rel}"],
                                   capture_output=True, check=False)
            if shown.returncode:
                continue
            # read_text() translates newlines the same way, so hashes stay comparable.
            text = shown.stdout.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
            if digest(text) == sha256:
                return read_source(path, text)[1]
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError):
        pass
    return None


def review_status(catalog, files):
    """Apply the refreshed catalog the way the map build does and list the stale duties."""
    org = catalog["organization_source"]
    articles = []
    for name in catalog["source_snapshots"]:
        if name in files:
            path, source = files[name]
            parsed, _ = ks.parse_md(path, path.stem.split("_", 1)[0], text=source.text)
            articles += [a for a in parsed if not a.is_supplementary]
    texts = {name: files[name][1].text for name in catalog["source_snapshots"] if name in files}
    departments = parse_departments(texts[org]) + parse_overseas_offices(texts[org])
    stats = apply_reviews(departments, articles, texts, catalog, build_relations(articles, texts),
                          load_delegation(catalog, CATALOG.parent))
    stale = [{"department": d["id"], "duty_id": t["id"], "title": t["title"]}
             for d in departments for t in d["duties"] if t["review"]["status"] == "stale"]
    return stats, stale


def markdown(report):
    lines = ["## 규정 지도 내용검토 대조", ""]
    lines.append(f"지도에서 '재검토 필요'로 표시되는 업무: **{report['stale_duties']}개**")
    if report["refreshed"] and report["written"]:
        lines += ["", "### 판본 표기만 갱신한 규정", "",
                  "읽은 조문과 인용 조문의 본문이 검토 당시와 같아 해시·개정 표기만 옮겼습니다. 연결 판단은 바꾸지 않았습니다.", ""]
    elif report["refreshed"]:
        lines += ["", "### 판본 표기만 갱신할 수 있는 규정", "",
                  "읽은 조문과 인용 조문의 본문이 검토 당시와 같습니다. 아직 저장하지 않았으며 ALIO 동기화나 `--write`로 반영합니다.", ""]
        for r in report["refreshed"]:
            lines.append(f"- {r['source']}: {r['from_revision']} → {r['to_revision']} "
                         f"(읽은 조문 {r['read_articles']}개, 인용 조문 {r['cited_articles']}개 동일)")
    if report["review_needed"]:
        lines += ["", "### 재검토가 필요한 규정", "",
                  "아래 규정은 자동으로 갱신하지 않았습니다. 지도는 영향을 받는 연결을 숨기고 '재검토 필요'로 표시합니다."]
        for r in report["review_needed"]:
            revision = f"{r['from_revision']} → {r['to_revision'] or '확인 불가'}"
            lines += ["", f"#### {r['source']} ({revision})", "", "바뀐 내용:"]
            lines += [f"- {reason}" for reason in r["reasons"]]
            lines += ["", f"영향을 받는 업무 {len(r['duties'])}개:"]
            shown = r["duties"][:40]
            lines += [f"- {d['department']} · {d['duty_id']} {d['title']}".rstrip() for d in shown]
            if len(r["duties"]) > len(shown):
                lines.append(f"- 외 {len(r['duties']) - len(shown)}개")
    if not report["refreshed"] and not report["review_needed"]:
        lines += ["", "검토 기록의 모든 규정이 현재 원문과 같습니다."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--write", action="store_true", help="기계적 갱신을 content_reviews.json에 저장")
    parser.add_argument("--markdown", type=Path, help="사람이 읽을 보고서를 저장할 경로")
    parser.add_argument("--json", type=Path, help="기계가 읽을 보고서를 저장할 경로")
    args = parser.parse_args(argv)

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    files = regulation_files()
    current = {name: source for name, (_, source) in files.items()}
    baselines = {}
    for name, snapshot in catalog["source_snapshots"].items():
        if name in files and digest(files[name][1].text) != snapshot["sha256"]:
            baselines[name] = git_baseline(files[name][0], snapshot["sha256"])
    org_text = current[catalog["organization_source"]].text
    departments = parse_departments(org_text) + parse_overseas_offices(org_text)
    refreshed, report = refresh(catalog, current, baselines, departments)
    # The count describes the catalog as saved: refreshed with --write, unchanged otherwise.
    stats, stale = review_status(refreshed if args.write else catalog, files)
    report.update(stale_duties=stats["stale_duties"], stale=stale, written=bool(args.write))
    if args.write and report["refreshed"]:
        CATALOG.write_text(json.dumps(refreshed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    text = markdown(report)
    print(text, end="")
    if args.markdown:
        args.markdown.write_text(text, encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
