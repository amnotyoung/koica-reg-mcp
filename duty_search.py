"""Local retrieval of reviewed duty evidence. No network or model dependencies."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

CATALOG = Path(__file__).resolve().parent / "data/duty_links.json"


def fingerprints(articles, attachments):
    """Bind links to the actual in-memory index, including both duty annexes."""
    hashes = defaultdict(hashlib.sha256)
    for item in (*articles, *attachments):
        fields = vars(item).copy()
        fields.pop("file", None)  # filesystem spelling differs between macOS and Linux
        hashes[item.source].update(json.dumps(fields, ensure_ascii=False, sort_keys=True).encode())
    return {name: digest.hexdigest() for name, digest in hashes.items()}


def compact(text):
    return re.sub(r"[^가-힣a-z0-9]", "", unicodedata.normalize("NFC", text).lower())


def grams(text):
    return {text[i:i+n] for n in (2, 3) for i in range(len(text)-n+1)}


# Different programmes share generic duty labels, notably 사업 종료 보고.
PROGRAMS = {
    "다자협력사업": ("다자협력", "국제기구", "다자사업"),
    "프로젝트": ("프로젝트", "국별협력사업"),
    "국내초청연수": ("연수생", "초청연수", "연수사업", "연수후보", "연수과정", "국별연수"),
    "해외봉사단파견": ("봉사단", "활동단원", "단원귀국"),
    "민관협력": ("민관협력",),
    "긴급구호": ("긴급구호",),
}
OFFICE = re.compile(r"(?:해외|국외)?사무소(?:에서|의|가|는|에)?")
NOISE = re.compile(r"koica|한국국제협력단|코이카|(?:어떤|관련|적용하는)?규정|알려줘|찾아줘|어떻게|참고할조문")
GENERIC = {"사업", "지원", "관리", "계획", "수립", "보고", "실시", "평가", "결과", "업무", "작성"}


def office_phrase_score(text, full):
    """Require independent details for a strong match to a long office duty."""
    common = grams(text) & grams(full)
    spans = [text[i:i+4] for i in range(len(text) - 3) if text[i:i+4] in full]
    distinctive = set(spans) - {
        "실시결과", "결과보고", "계획수립", "사업관리", "사업계획", "신규사업",
        "업무지원", "사업집행", "사업수행", "사업평가", "해외사무소", "사업종료",
    }
    # Handle particles and reordered wording between operational terms, e.g.
    # "기자재가 ... 통관과 설치". Avoid boosting on a shared programme name alone.
    anchors = {
        term for term in ("기자재", "통관", "설치", "약정", "체결", "임기", "연장", "귀국",
                          "단원", "예산", "경미", "변경", "집행", "입찰", "법규", "환경",
                          "협의", "기획", "평가", "계약", "조사", "훈련", "선발", "후보자")
        if term in text and term in full
    }
    action_score = min(0.70, 0.35 + 0.08 * len(anchors)) if len(anchors) >= 2 else 0
    if not distinctive:
        return action_score
    # A single common noun should not override a more specific question.
    # A draft, final plan and later change can have the same programme name.
    stage = any(t in common for t in ("초안", "최종", "변경", "중도", "연장", "취소"))
    phrase_score = 0.20 + 0.03 * len(common - GENERIC) + 0.025 * len(distinctive)
    return min(0.70, max(action_score, phrase_score) + (0.10 if stage else 0))


def query_scope(query):
    # 별표의 "업무명 - 세부 내용"에서 세부 업무 하나가 전체 검색 범위를
    # 바꾸지 않도록 한다. 세부 내용은 유사도 계산에는 그대로 포함한다.
    heading = compact(re.split(r"\s+-\s+|\n", query.strip(), maxsplit=1)[0])
    office = bool(OFFICE.search(heading))
    programs = [p for p, cues in PROGRAMS.items() if any(c in heading for c in cues)]
    return office, programs


class DutyIndex:
    def __init__(self, rows):
        self.rows = rows
        self.features = []
        self.postings = defaultdict(list)
        for i, row in enumerate(rows):
            title, text = compact(row["title"]), compact(row["text"])
            fields = (grams(title), grams(text))
            self.features.append((title, text, fields))
            for term in fields[1] | fields[0]:
                self.postings[term].append(i)
        self.weights = {g: math.log(1 + len(rows) / len(ids)) for g, ids in self.postings.items()}

    def match(self, query):
        raw = compact(query)
        office, programs = query_scope(query)
        if len(programs) > 1:
            return None
        text = NOISE.sub("", OFFICE.sub("", raw) if office else raw)
        if office:
            text = re.sub(r"약정[을를]?맺", "약정체결", text)
        if len(text) < 4:
            return None
        q = grams(text)
        candidates = {i for g in q for i in self.postings.get(g, ())}
        scores = []
        for i in sorted(candidates):
            row = self.rows[i]
            dept = row["department"]
            overseas = dept.startswith("해외사무소 / ")
            if office and not overseas:
                continue
            if overseas and programs and programs[0] not in dept:
                continue
            title, full, fields = self.features[i]
            exact = text == full or text == title
            best = 0.0
            for field in fields:
                common = field & q
                if not (common - GENERIC) or len(common) < 3:
                    continue
                # Rare shared phrases carry more evidence than generic 업무/관리/계획.
                mass = math.fsum(self.weights[g] for g in common)
                norm = math.fsum(self.weights[g] for g in field)
                best = max(best, mass / math.sqrt(norm * len(q) * 5))
            if office and not exact:
                best = max(best, office_phrase_score(text, full))
            if exact:
                best = 1.0
            elif best:
                if overseas and programs:
                    best += 0.10
                best = min(0.94, best)
            if best >= 0.34:
                scores.append((best, i))
        if not scores:
            return None
        scores.sort(reverse=True)
        score, index = scores[0]
        row = self.rows[index]
        for other_score, other in scores[1:]:
            if score - other_score > 0.055:
                break
            if row["links"] != self.rows[other]["links"]:
                return None
        return row, score


def compile_rows(data, articles, attachments):
    if data["version"] != 1:
        raise ValueError("unsupported duty map")
    actual = fingerprints(articles, attachments)
    fresh = {s for s, h in data["fingerprints"].items() if actual.get(s) == h}
    if data["organization"] not in fresh:
        return []
    numbers = defaultdict(list)
    for i, article in enumerate(articles):
        if not article.is_supplementary:
            numbers[article.source, article.article].append(i)
    rows = []
    for duty in data["duties"]:
        links = []
        for link in duty["links"]:
            name = link["source"]
            if name not in fresh or not fresh.issuperset(link["dependencies"]):
                continue
            indices = [numbers[name, article][0] for article in link["articles"]
                       if len(numbers[name, article]) == 1]
            if indices and link["level"] in {"core", "supporting"}:
                links.append((name, link["level"], indices))
        if links:
            rows.append({"text": duty["text"], "department": duty["department"],
                         "title": duty["title"], "links": links})
    return rows


def load(articles, attachments):
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    return DutyIndex(compile_rows(data, articles, attachments))


def boost(index, query, ranked, articles, allowed):
    """Promote at most one article per linked regulation, with provenance."""
    match = index.match(query)
    if not match:
        return ranked, {}
    duty, confidence = match
    office, _ = query_scope(query)
    strong = confidence >= (0.40 if office else 0.60)
    scores = dict(ranked)
    notes = {}
    query_grams = grams(compact(query))
    for order, (source, level, indices) in enumerate(duty["links"][:4]):
        if not strong and level != "core":
            continue
        if strong:
            eligible = [i for i in indices if allowed[i]]
        else:
            # Neighbouring duties can suggest a source, not an unseen article.
            eligible = [i for (kind, i), _ in ranked if kind == "article" and allowed[i]
                        and articles[i].source == source and not articles[i].is_supplementary]
        if not eligible:
            continue

        def relevance(i):
            title = grams(compact(articles[i].article_title))
            overlap = len(title & query_grams)
            # A matching action in the heading is more specific than a generic
            # definition article that merely names the programme.
            return 0.012 * overlap + min(0.02, scores.get(("article", i), 0))

        i = max(eligible, key=relevance) if strong else eligible[0]
        key = ("article", i)
        previous = scores.get(key, 0)
        if strong:
            floor = (0.062 if level == "core" else 0.022) + 0.012 * confidence
            scores[key] = max(previous, floor + previous * 0.25 - order * 0.004)
        else:
            scores[key] += 0.025 * confidence
        if level == "supporting":
            review = "참고 규정 · 이 업무의 직접 근거로 단정하지 않음"
        elif not strong:
            review = "유사 업무의 관련 규정 · 해당 조문의 적용 여부 미확인"
        else:
            review = "AI 부분 검토 · 적용 여부는 원문 확인"
        notes[key] = {"department": duty["department"], "duty": duty["title"],
                      "priority": level, "basis": "reviewed_article" if strong else "related_source",
                      "review": review}
    return sorted(scores.items(), key=lambda item: -item[1]), notes
