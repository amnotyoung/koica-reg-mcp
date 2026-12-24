"""Model-free checks for the duty→regulation retrieval evaluation."""
import math
import unittest

from regulation_map.duty_eval import derive, evaluate, ranked_sources, score_case, split_for, summarize


def link(source, level, order):
    return {"source": source, "priority": {"level": level, "order": order}}


def duty(duty_id, text, links, status="partial"):
    return {"id": duty_id, "title": text.split("\n")[0], "text": text, "links": links,
            "review": {"status": status}}


def map_data(departments):
    return {"departments": departments,
            "meta": {"citation": "직제규정 시행세칙 [별표 4]", "organization_revision": "r",
                     "corpus_sha256": "c", "reviews": {"reviewed_at": "2026-11-06", "reviewer": "AI"}}}


CASE = {"expected": [{"source": "A", "level": "core", "order": 1},
                     {"source": "B", "level": "supporting", "order": 2},
                     {"source": "C", "level": "conditional", "order": 3}]}


class DeriveTests(unittest.TestCase):
    def test_shared_duty_text_becomes_one_case_with_all_departments(self):
        links = [link("A", "core", 1)]
        data = map_data([
            {"id": "실 / 1팀", "division": "본부", "duties": [duty("d1", "사업  관리\n- 계획", links)]},
            {"id": "실 / 2팀", "division": "본부", "duties": [duty("d4", "사업 관리\n- 계획", links)]},
        ])
        cases = derive(data)["cases"]
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["departments"], ["실 / 1팀", "실 / 2팀"])
        self.assertEqual(cases[0]["query"], "사업 관리 - 계획")

    def test_unanswerable_stale_and_ambiguous_duties_are_left_out(self):
        data = map_data([
            {"id": "해외사무소 / 가", "division": "해외사무소", "duties": [
                duty("d1", "같은 문구", [link("A", "core", 1)]),
                duty("d2", "근거 없음", [], status="no_direct_basis"),
                duty("d3", "원문 변경", [link("A", "core", 1)], status="stale"),
                duty("d4", "사무소 업무", [link("B", "supporting", 1)])]},
            {"id": "해외사무소 / 나", "division": "해외사무소", "duties": [
                duty("d1", "같은 문구", [link("B", "core", 1)])]},
        ])
        result = derive(data)
        self.assertEqual([c["query"] for c in result["cases"]], ["사무소 업무"])
        self.assertEqual(result["cases"][0]["scope"], "overseas")
        self.assertEqual(result["excluded_ambiguous"], [["해외사무소 / 가#d1", "해외사무소 / 나#d1"]])

    def test_split_is_stable_for_the_same_text(self):
        self.assertEqual(split_for("사업 관리"), split_for("사업 관리"))
        self.assertIn(split_for("사업 관리"), ("dev", "test"))


class ScoreTests(unittest.TestCase):
    def test_sources_are_ranked_by_first_article(self):
        rows = [{"source": "B"}, {"source": "A"}, {"source": "B"}, {"source": "C"}]
        self.assertEqual(ranked_sources(rows), ["B", "A", "C"])

    def test_perfect_ranking_scores_one(self):
        scores = score_case(CASE, ["A", "B", "C"], ["A", "B", "C"])
        self.assertEqual(scores, {"core_top1": True, "core_in_call": 1.0, "recall_call": 1.0,
                                  "recall10_pool": 1.0, "ndcg10_pool": 1.0})

    def test_conditional_link_is_not_required_but_counts_in_ndcg(self):
        scores = score_case(CASE, ["X", "B"], ["X", "B"])
        self.assertFalse(scores["core_top1"])
        self.assertEqual(scores["core_in_call"], 0.0)
        self.assertEqual(scores["recall_call"], 0.5)
        ideal = 3 + 2 / math.log2(3) + 1 / 2
        self.assertAlmostEqual(scores["ndcg10_pool"], (2 / math.log2(3)) / ideal)

    def test_metrics_without_a_target_are_skipped_not_zero(self):
        case = {"expected": [{"source": "C", "level": "conditional", "order": 1}]}
        scores = score_case(case, ["C"], ["C"])
        self.assertIsNone(scores["core_top1"])
        self.assertIsNone(scores["recall_call"])
        summary = summarize([{"scores": scores}])
        self.assertEqual(summary["core_in_call"], {"mean": None, "n": 0})
        self.assertEqual(summary["ndcg10_pool"], {"mean": 1.0, "n": 1})

    def test_evaluate_uses_a_ten_result_call_and_a_deeper_pool(self):
        calls = []

        def fake_search(query, limit, mode):
            calls.append(limit)
            return [{"source": "A"}] if limit == 10 else [{"source": "Z"}, {"source": "A"}]

        case = dict(CASE, id="x", scope="headquarters", split="dev", query="q")
        row = evaluate([case], fake_search, "hybrid")[0]
        self.assertEqual(calls, [10, 50])
        self.assertEqual(row["call_sources"], ["A"])
        self.assertEqual(row["pool_top10"], ["Z", "A"])


class HeldOutLinksTests(unittest.TestCase):
    def test_no_copy_of_scored_duty_in_reference_bank(self):
        import duty_search
        from regulation_map.duty_eval import evaluation_index
        rows = [dict(text=text, title=text) for text in ("연수생 선발", "연수생   선발", "단원 귀국", "예산 편성")]
        bank = duty_search.DutyIndex(rows)
        for split in ("dev", "test"):
            other = evaluation_index(bank, split, "crossfit")
            self.assertEqual(other.rows, [r for r in rows if split_for(" ".join(r["text"].split())) != split])
        self.assertEqual(evaluation_index(bank, "dev", "off").rows, [])
        self.assertIs(evaluation_index(bank, "dev", "all"), bank)


if __name__ == "__main__":
    unittest.main()
