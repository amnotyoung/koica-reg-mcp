"""The ALIO-sync refresh may only carry a review forward when what was read is unchanged."""
from copy import deepcopy
import unittest

import koica_search as ks
from regulation_map.build import ORG
from regulation_map.refresh_snapshots import read_source, refresh
from regulation_map.reviews import apply_reviews, digest

FUNDS = "회계규정"


def regulation(name, revision, *articles):
    """Markdown in the extracted format: first-line revision, then articles."""
    body = "".join(f"### {number}({title}) {text}\n\n" for number, title, text in articles)
    return f"# {name} ({revision})\n\n{body}"


def source(name, text):
    return read_source(ks.DATA_DIR / f"규정_{name}.md", text)[1]


class RefreshSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.old = {
            FUNDS: regulation(FUNDS, "2026.01.01 개정",
                              ("제1조", "목적", "자금의 출납을 관리한다."),
                              ("제2조", "정의", "출납이란 현금의 수입과 지출을 말한다."),
                              ("제3조", "위원회", "위원회를 둘 수 있다.")),
            ORG: regulation(ORG, "2026.01.01 개정", ("제1조", "목적", "조직을 정한다.")),
        }
        self.departments = [{"id": "재무회계팀", "duties": [{"id": "d1", "title": "자금관리", "text": "자금관리"}]}]
        funds = source(FUNDS, self.old[FUNDS])
        self.catalog = {
            "schema_version": 2, "reviewer": "AI 내용검토", "reviewed_at": "2026-11-05", "priority_policy": {},
            "organization_source": ORG,
            "source_snapshots": {
                FUNDS: {"sha256": digest(self.old[FUNDS]), "revision": "2026.01.01 개정",
                        "read_articles": ["제1조", "제2조"]},
                ORG: {"sha256": digest(self.old[ORG]), "revision": "2026.01.01 개정", "read_articles": ["제1조"]}},
            "links": {"funds": {
                "source": FUNDS, "role": "자금·출납", "rationale": "자금 출납 절차", "condition": "자금 출납 업무",
                "evidence": [{"source": FUNDS, "article": "제1조", "title": "목적", "revision": "2026.01.01 개정",
                              "quote": "자금의 출납", "body_sha256": digest(funds.articles["제1조"][0][1])}]}},
            "duty_reviews": [{"department": "재무회계팀", "duty_id": "d1", "duty_sha256": digest("자금관리"),
                              "link_ids": ["funds"],
                              "priorities": {"funds": {"level": "core", "order": 1, "reason": "자금 출납을 직접 다룸"}},
                              "scope": "자금 출납 부분", "gaps": []}]}

    def run_refresh(self, new_funds, baseline=True):
        current = {FUNDS: source(FUNDS, new_funds), ORG: source(ORG, self.old[ORG])}
        baselines = {FUNDS: source(FUNDS, self.old[FUNDS])} if baseline else {}
        before = deepcopy(self.catalog)
        refreshed, report = refresh(self.catalog, current, baselines, self.departments)
        self.assertEqual(self.catalog, before, "the input catalog must not be modified")
        return refreshed, report

    def stale_duties(self, catalog, funds_text):
        articles = []
        texts = {FUNDS: funds_text, ORG: self.old[ORG]}
        for name, text in texts.items():
            articles += ks.parse_md(ks.DATA_DIR / f"규정_{name}.md", "규정", text=text)[0]
        return apply_reviews(deepcopy(self.departments), articles, texts, catalog, [])["stale_duties"]

    def test_unchanged_reading_scope_is_carried_forward(self):
        # 읽지 않은 제3조 개정, 조문 제목 변경, 신설 조문, 첫 줄 개정 표기만 바뀐 경우.
        new = regulation(FUNDS, "2026.11.23 개정",
                         ("제1조", "목적 및 범위", "자금의 출납을 관리한다."),
                         ("제2조", "정의", "출납이란 현금의 수입과 지출을 말한다."),
                         ("제3조", "위원회", "위원회를 두며 위원장은 이사장이 정한다."),
                         ("제4조", "보칙", "그 밖의 사항은 따로 정한다."))
        self.assertEqual(self.stale_duties(self.catalog, new), 1)
        refreshed, report = self.run_refresh(new)
        self.assertEqual(report["review_needed"], [])
        self.assertEqual([r["source"] for r in report["refreshed"]], [FUNDS])
        snapshot = refreshed["source_snapshots"][FUNDS]
        self.assertEqual((snapshot["sha256"], snapshot["revision"]), (digest(new), "2026.11.23 개정"))
        self.assertEqual(snapshot["read_articles"], ["제1조", "제2조"])
        evidence = refreshed["links"]["funds"]["evidence"][0]
        self.assertEqual((evidence["revision"], evidence["title"]), ("2026.11.23 개정", "목적 및 범위"))
        self.assertEqual(evidence["body_sha256"], self.catalog["links"]["funds"]["evidence"][0]["body_sha256"])
        self.assertEqual(refreshed["duty_reviews"], self.catalog["duty_reviews"])
        self.assertEqual(self.stale_duties(refreshed, new), 0)

    def test_changed_cited_body_needs_review_even_when_quote_remains(self):
        new = regulation(FUNDS, "2026.11.23 개정",
                         ("제1조", "목적", "자금의 출납을 관리하되, 이사장이 정하는 경우는 제외한다."),
                         ("제2조", "정의", "출납이란 현금의 수입과 지출을 말한다."))
        refreshed, report = self.run_refresh(new)
        self.assertEqual(refreshed, self.catalog)
        self.assertEqual(report["refreshed"], [])
        entry, = report["review_needed"]
        self.assertEqual(entry["reasons"], ["인용 조문 제1조 — 본문 변경, 인용문은 남아 있음"])
        self.assertEqual(entry["duties"], [{"department": "재무회계팀", "duty_id": "d1", "title": "자금관리"}])
        self.assertEqual(self.stale_duties(refreshed, new), 1)

    def test_removed_quote_or_article_needs_review(self):
        reworded = regulation(FUNDS, "2026.11.23 개정",
                              ("제1조", "목적", "현금 수납과 지급을 관리한다."),
                              ("제2조", "정의", "출납이란 현금의 수입과 지출을 말한다."))
        _, report = self.run_refresh(reworded)
        self.assertEqual(report["review_needed"][0]["reasons"], ["인용 조문 제1조 — 본문 변경, 인용문 없음"])
        deleted = regulation(FUNDS, "2026.11.23 개정", ("제2조", "정의", "출납이란 현금의 수입과 지출을 말한다."))
        refreshed, report = self.run_refresh(deleted)
        self.assertEqual(refreshed, self.catalog)
        self.assertEqual(report["review_needed"][0]["reasons"], ["인용 조문 제1조 — 현재 원문에 없음"])

    def test_changed_article_that_was_read_but_not_cited_needs_review(self):
        new = regulation(FUNDS, "2026.11.23 개정",
                         ("제1조", "목적", "자금의 출납을 관리한다."),
                         ("제2조", "정의", "출납이란 현금과 예금의 수입과 지출을 말한다."))
        refreshed, report = self.run_refresh(new)
        self.assertEqual(refreshed, self.catalog)
        self.assertEqual(report["review_needed"][0]["reasons"], ["읽은 조문 제2조 — 본문 변경"])

    def test_missing_review_baseline_or_revision_is_not_guessed(self):
        same_articles = self.old[FUNDS].replace("2026.01.01 개정", "2026.11.23 개정")
        refreshed, report = self.run_refresh(same_articles, baseline=False)
        self.assertEqual(refreshed, self.catalog)
        self.assertIn("검토 당시 원문", report["review_needed"][0]["reasons"][0])
        no_revision = self.old[FUNDS].replace(" (2026.01.01 개정)", "", 1)
        refreshed, report = self.run_refresh(no_revision)
        self.assertEqual(refreshed, self.catalog)
        self.assertIn("개정 표기", report["review_needed"][0]["reasons"][0])

    def test_source_searched_for_an_evidence_gap_needs_its_whole_body_unchanged(self):
        review = self.catalog["duty_reviews"][0]
        review.update(link_ids=[], priorities={}, outcome="no_direct_basis", searched_sources=[FUNDS],
                      gaps=["직접 근거 없음"])
        self.catalog["links"] = {}
        new = self.old[FUNDS].replace("2026.01.01 개정", "2026.11.23 개정") + "### 제4조(자금관리) 자금관리 업무를 둔다.\n"
        refreshed, report = self.run_refresh(new)
        self.assertEqual(refreshed, self.catalog)
        self.assertEqual(report["review_needed"][0]["reasons"], ["탐색 범위 조문 제4조 — 신설"])

    def test_organization_source_needs_every_reviewed_duty_unchanged(self):
        new_org = regulation(ORG, "2026.11.23 개정", ("제1조", "목적", "조직을 정한다."))
        current = {FUNDS: source(FUNDS, self.old[FUNDS]), ORG: source(ORG, new_org)}
        baselines = {ORG: source(ORG, self.old[ORG])}
        refreshed, report = refresh(self.catalog, current, baselines, self.departments)
        self.assertEqual([r["source"] for r in report["refreshed"]], [ORG])
        changed = [{"id": "재무회계팀", "duties": [{"id": "d1", "title": "자금관리", "text": "자금관리 및 결산"}]}]
        refreshed, report = refresh(self.catalog, current, baselines, changed)
        self.assertEqual(refreshed, self.catalog)
        self.assertEqual(report["review_needed"][0]["reasons"], ["업무분장 재무회계팀 d1 — 본문 변경"])


if __name__ == "__main__":
    unittest.main()
