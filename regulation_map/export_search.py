"""Generate the portable duty/evidence lookup from the validated public map."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import koica_search as ks
from duty_search import fingerprints
from regulation_map.build import assemble, ORG


def export():
    data = assemble()
    duties = []
    sources = {ORG}
    for department in data["departments"]:
        for duty in department["duties"]:
            if duty["review"]["status"] != "partial":
                continue
            links = []
            for link in duty["links"]:
                level = link["priority"]["level"]
                if level == "conditional":
                    continue
                name = link["source"]
                evidence = link["evidence"]
                numbers = list(dict.fromkeys(e["article"] for e in evidence if e["source"] == name))
                dependencies = sorted({e["source"] for e in evidence} - {name})
                sources.update([name, *dependencies])
                links.append(dict(source=name, level=level, articles=numbers, dependencies=dependencies))
            if links:
                duties.append(dict(department=department["id"], text=" ".join(duty["text"].split()),
                                   title=duty["title"], links=links))
    articles, attachments = [], []
    for path in sorted(ks.DATA_DIR.glob("*.md")):
        if path.name not in ks.CATEGORY_AGGREGATE_FILES:
            a, b = ks.parse_md(path, path.stem.split("_", 1)[0])
            articles.extend(a)
            attachments.extend(b)
    digests = fingerprints(articles, attachments)
    return dict(version=1, reviewed_at=data["meta"]["reviews"]["reviewed_at"],
                organization=ORG, fingerprints={s: digests[s] for s in sorted(sources)}, duties=duties)


if __name__ == "__main__":
    result = export()
    (ROOT / "data/duty_links.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(result['duties'])} duties")
