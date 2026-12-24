import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import koica_search as ks


class CitationSourceTests(unittest.TestCase):
    def setUp(self):
        self.articles = [
            ks.Article("규정", source, "2026.11.01 개정", "sample.md", "",
                       f"제{n}조", n, 0, "목적", "본문")
            for source in ("인사규정", "인사규정 시행세칙")
            for n in (1, 2)
        ]
        self.enterContext(patch.object(ks, "load_index", return_value=self.articles))

    def test_new_or_unknown_names_do_not_inherit_prior_source(self):
        for unknown in ["가상의달빛규정", "가짜인사규정", "「가짜 인사규정」", "인사규정 특별지침"]:
            with self.subTest(unknown=unknown):
                rows = ks.verify_citation(f"인사규정 제1조. {unknown} 제2조 및 제1조")
                self.assertEqual([r["status"] for r in rows], ["ok", "unknown_source", "unknown_source"])

    def test_explicit_switch_and_coordinated_citations(self):
        rows = ks.verify_citation("「인사규정」 제1조 및 제2조, 「인사규정 시행세칙」의 제1조와 제2조. 제1조")
        self.assertEqual([r["citation"] for r in rows[:4]],
                         ["인사규정 제1조", "인사규정 제2조", "인사규정 시행세칙 제1조", "인사규정 시행세칙 제2조"])
        self.assertEqual(rows[-1]["status"], "unknown_source")

    def test_reference_graph_requires_unambiguous_source(self):
        graph = ks.find_references("인사", "1", include_mermaid=True)
        self.assertEqual(graph["status"], "ambiguous_source")
        self.assertEqual(graph["candidates"], ["인사규정", "인사규정 시행세칙"])
        self.assertEqual(graph["counts"], {"outgoing": 0, "incoming": 0})
        for name in graph["candidates"]:
            self.assertEqual(ks.find_references(name, "1")["target"]["source"], name)
        self.assertEqual(ks.find_references("시행세칙", "1")["status"], "ok")

    def test_supplementary_citation_does_not_verify_against_main_article(self):
        self.articles[0].is_supplementary = True
        rows = ks.verify_citation("「인사규정」 부칙 제1조 및 제2조")
        self.assertEqual([r["status"] for r in rows], ["ok", "not_found"])
        self.assertEqual(rows[0]["citation"], "인사규정 부칙 제1조")

    def test_exact_reference_in_body_uses_parent_not_its_implementing_rules(self):
        self.articles[-1].body = "「인사규정」 제1조 및 「가짜인사규정」 제1조"
        graph = ks.find_references("인사규정 시행세칙", "2")
        cross, external = graph["outgoing"]
        self.assertEqual(cross["citation"], "인사규정 제1조")
        self.assertEqual(external["scope"], "external")
        self.assertNotIn("page_url", external)

    def test_provenance_is_specific_to_source_and_revision(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(ks, "ROOT", root))
        (root / "data").mkdir()
        url = "https://www.alio.go.kr/item/itemBoard21110.do?idx=123"
        manifest = {"sources": [{"origin": "alio", "name": "인사규정", "revision": "2026.11.01",
                                 "page_url": url, "collected_at": "2026-11-02"}]}
        (root / "data/sources.json").write_text(json.dumps(manifest), encoding="utf-8")
        rows = ks.verify_citation("인사규정 제1조, 인사규정 시행세칙 제2조")
        self.assertEqual(rows[0]["revision"], self.articles[0].revision)
        self.assertEqual(rows[0]["page_url"], url)
        self.assertEqual(rows[0]["collected_at"], "2026-11-02")
        self.assertIsNone(rows[1]["page_url"])
        self.assertIsNone(rows[1]["collected_at"])
        self.articles[0].revision = "2025.01.01 개정"
        self.assertIsNone(ks.get_article("인사규정", "1")[0]["page_url"])

    def test_claim_is_unchecked_even_when_article_is_real(self):
        rows = ks.verify_citation("인사규정 제1조에 따라 매달 100일을 쉰다. 인사규정 제2조(목적)")
        self.assertEqual([r["verification_scope"] for r in rows], ["article", "article_and_title"])
        for row in rows:
            self.assertEqual(row["status"], "ok")
            self.assertIsNone(row["claim_verified"])

    def test_main_citation_cannot_be_verified_by_supplement_only(self):
        self.articles[0].is_supplementary = True
        self.assertEqual(ks.verify_citation("인사규정 제1조")[0]["status"], "not_found")
