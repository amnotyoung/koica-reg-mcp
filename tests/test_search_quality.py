"""The quality contract is testable without vectors, the map or the network."""
import unittest
from unittest.mock import patch

import search_quality as quality
from evaluate_semantic_quality import CASES


class QualityGateTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "articles": {"paraphrase": {"hits": [14, 15, 15]},
                         "general": {"hits": [13, 15, 15]}},
            "lookup_errors": [],
            "duty": {"cases": 221, "core_top1_n": 165, "recall_call_n": 214,
                     "core_top1": .39, "core_in_call": .81, "recall_call": .72},
        }

    def test_keyword_catching_up_is_not_a_regression(self):
        self.report["articles"]["keyword"] = {"hits": [15, 15, 15]}
        self.assertFalse(quality.failures(self.report, True))

    def test_top_ranks_cannot_hide_behind_perfect_top_ten(self):
        for counts in ([11, 15, 15], [12, 13, 15], [14, 14, 14]):
            self.report["articles"]["paraphrase"]["hits"] = counts
            self.assertTrue(quality.failures(self.report, False))

    def test_missing_or_small_duty_population_fails_host_gate(self):
        for name in tuple(self.report["duty"]):
            with self.subTest(name=name), patch.dict(self.report["duty"], {name: 0}):
                self.assertTrue(quality.failures(self.report, True))
        del self.report["duty"]
        self.assertTrue(quality.failures(self.report, True))
        self.assertFalse(quality.failures(self.report, False))

    def test_wrong_lookup_is_blocking(self):
        self.report["lookup_errors"].append("없는 조문")
        self.assertTrue(quality.failures(self.report, False))

    def test_supplementary_number_collision_does_not_score(self):
        target = "가규정 제1조"
        rows = [{"citation": target, "is_supplementary": True}]
        self.assertEqual(quality.article_rank(rows, target), 11)
        rows.append({"citation": target, "is_supplementary": False})
        self.assertEqual(quality.article_rank(rows, target), 2)

    def test_fallback_is_never_a_hybrid_hit(self):
        with patch.object(quality.ks, "search", return_value=[{"search_mode": "keyword_fallback"}]):
            with self.assertRaisesRegex(RuntimeError, "폴백"):
                quality.measure({"test": [("질문", "규정 제1조")]}, [], "hybrid", None)

    def test_case_sets_are_disjoint_and_complete(self):
        sets = quality.article_sets(CASES)
        self.assertEqual({k: len(v) for k, v in sets.items()},
                         {"paraphrase": 15, "general": 16, "new_topics": 16, "unseen": 24})
        self.assertEqual(len({q for cases in sets.values() for q, _ in cases}), 71)

    def test_unavailable_core_is_not_a_miss(self):
        rows = [{"core_top1": None, "core_in_call": None, "recall_call": .5,
                 "unlisted": 1, "returned": 2},
                {"core_top1": False, "core_in_call": 0, "recall_call": 0,
                 "unlisted": 0, "returned": 0}]
        result = quality.summarize(rows)
        self.assertEqual(result["core_top1_n"], 1)
        self.assertEqual(result["recall_call_n"], 2)
        self.assertEqual(result["no_core"], 1)


if __name__ == "__main__":
    unittest.main()
