"""Model-free tests of duty matching, freshness, filtering and ambiguity."""
from dataclasses import replace
import unittest
from unittest.mock import patch

import duty_search as ds
import koica_search as ks
import semantic_search


def article(name, number, title):
    return ks.Article(category="규정", source=name, revision="2026", file="", chapter="",
                      article=f"제{number}조", article_no=number, article_sub=0,
                      article_title=title, body="근거 본문")


class DutySearchTests(unittest.TestCase):
    def setUp(self):
        self.articles = [article("직제규정 시행세칙", 1, "조직"),
                         article("국별협력사업 규정", 23, "종료보고"),
                         article("국제기구사업 규정", 31, "보고서 제출")]
        self.data = dict(version=1, organization=self.articles[0].source,
                         fingerprints=ds.fingerprints(self.articles, []), duties=[])
        for i, program in enumerate(("프로젝트", "다자협력사업"), 1):
            target = self.articles[i]
            self.data["duties"].append(dict(
                title="사업 종료 보고", text="사업 종료 보고",
                department=f"해외사무소 / 사업집행({program})",
                links=[dict(source=target.source, level="core",
                            articles=[target.article], dependencies=[])]))
        self.bank = ds.DutyIndex(ds.compile_rows(self.data, self.articles, []))

    def test_detail_does_not_restrict_whole_query(self):
        for separator in (" - ", "\n- "):
            query = "인재양성사업 예산 관리" + separator + "해외사무소 봉사단 교육비 지원"
            self.assertEqual(ds.query_scope(query), (False, []))
        self.assertEqual(ds.query_scope("사무소에서 다자협력사업 종료 보고 - 정산"),
                         (True, ["다자협력사업"]))

    def test_ambiguous_query_requires_program(self):
        self.assertIsNone(self.bank.match("사무소에서 사업 종료 보고"))
        self.assertIsNone(self.bank.match("프로젝트와 다자협력사업 종료 보고"))
        self.assertIsNone(self.bank.match("사무소 직원의 연차휴가"))
        for i, programme in enumerate(("프로젝트", "다자협력사업"), 1):
            row, _ = self.bank.match(f"해외사무소에서 {programme} 종료 보고를 하려면?")
            self.assertEqual(row["links"][0][0], self.articles[i].source)

    def test_stale_index_and_dependent_sources_are_excluded(self):
        changed = list(self.articles)
        changed[1] = replace(changed[1], body="개정됨")
        self.assertEqual(len(ds.compile_rows(self.data, changed, [])), 1)
        self.data["duties"][1]["links"][0]["dependencies"] = [changed[1].source]
        self.assertEqual(ds.compile_rows(self.data, changed, []), [])
        self.assertEqual(ds.compile_rows(self.data, self.articles[1:], []), [])

    def test_conditional_or_supplementary_evidence_never_promoted(self):
        self.data["duties"][0]["links"][0]["level"] = "conditional"
        self.articles[2].is_supplementary = True
        self.data["fingerprints"] = ds.fingerprints(self.articles, [])
        self.assertEqual(ds.compile_rows(self.data, self.articles, []), [])

    def test_offline_search_contract_and_filters(self):
        query = "해외사무소 다자협력사업 종료보고"
        with (patch.object(ks, "load_index", return_value=self.articles),
              patch.object(ks, "load_attachments", return_value=[]),
              patch.object(semantic_search, "semantic_rank", return_value=[])):
            rows = ks.search(query, limit=2, duty_index=self.bank)
            self.assertEqual(rows[0]["citation"], "국제기구사업 규정 제31조")
            self.assertEqual(rows[0]["matched_by"], "duty")
            self.assertEqual(rows[0]["duty_match"]["basis"], "reviewed_article")
            for kwargs in ({"source": "국별협력사업 규정"}, {"category": "지침"},
                           {"include_attachments": True}, {"mode": "keyword"}, {"mode": "semantic"}):
                results = ks.search(query, duty_index=self.bank, **kwargs)
                self.assertFalse(any("duty_match" in r for r in results))

    def test_missing_catalog_does_not_break_search(self):
        with (patch.object(ds, "load", side_effect=FileNotFoundError),
              patch.object(ks, "_DUTY_CACHE", None),
              self.assertLogs("koica_search", level="WARNING")):
            self.assertEqual(ks._duty_index(self.articles, []).rows, [])
