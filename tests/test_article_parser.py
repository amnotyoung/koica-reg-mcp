import unittest

import koica_search as ks


class ArticleParserTests(unittest.TestCase):
    def parse(self, text):
        articles, _ = ks.parse_md(ks.DATA_DIR / "규정_테스트.md", "규정", text=text)
        return articles

    def test_bold_headings_separate_articles_and_keep_inline_body(self):
        # 2026-12-14 ALIO 동기화에서 일반 제목과 굵은 제목이 한 문서에 섞였다.
        articles = self.parse(
            "### 제30조(신고) 신고한다.\n"
            " **제30조의2(퇴직자 출자회사 취업심사위원회)**\n"
            "위원회를 둔다.\n"
            "**제31조(공정거래 원칙)** 원칙을 준수한다.\n"
            "**제32조(서비스 품질관리)** ① 과업 **성과물**을 평가한다.\n"
            "제33조(윤리 및 준법의무) 서약서를 제출한다."
        )
        self.assertEqual([a.article for a in articles],
                         ["제30조", "제30조의2", "제31조", "제32조", "제33조"])
        self.assertEqual(articles[0].body, "신고한다.")
        self.assertEqual(articles[1].body, "위원회를 둔다.")
        self.assertEqual(articles[3].article_title, "서비스 품질관리")
        self.assertEqual(articles[3].body, "① 과업 **성과물**을 평가한다.")

    def test_inline_reference_does_not_open_an_attachment(self):
        for heading in ("**제58조의2(징계양정의 기준)**", "제58조의2(징계양정의 기준)",
                        "### 제58조의2(징계양정의 기준)"):
            with self.subTest(heading=heading):
                body = "징계양정은 [별표 2]의 기준을 참고한다."
                articles, attachments = ks.parse_md(
                    ks.DATA_DIR / "지침_테스트.md", "지침",
                    text=f"{heading} {body}\n## [별표 2] 징계양정기준표\n실제 표",
                )
                self.assertEqual([(a.article, a.body) for a in articles], [("제58조의2", body)])
                self.assertEqual([(a.label, a.body) for a in attachments], [("[별표 2]", "실제 표")])

    def test_bold_supplement_does_not_replace_main_article(self):
        articles = self.parse(
            "**제1조(목적)** 목적을 정한다.\n"
            "**부칙 <2021.01.06.>**\n"
            "**제1조(시행일)** 이 지침은 공포한 날부터 시행한다."
        )
        self.assertEqual([(a.article_title, a.is_supplementary) for a in articles],
                         [("목적", False), ("시행일", True)])

    def test_supplement_heading_variants_open_a_supplement(self):
        # 보수규정은 "부칙"만 굵게 쓰고 날짜를 바로 붙이거나 한 칸 띄운다.
        for heading in ("**부칙**<1995.10.23.>", "**부칙** <2026.12.10.>", "**부칙 <2021.01.06.>**",
                        "**부 칙** <2016.07.19.>", "부칙<2021.06.24.>", "부 칙 <2016.07.19.>",
                        "**부칙**", "부칙"):
            with self.subTest(heading=heading):
                articles = self.parse(
                    "**제1조(목적)** 목적을 정한다.\n\n"
                    f"{heading}\n\n"
                    "**제1조(시행일)** 승인을 받은 날부터 시행한다.\n\n"
                    f"{heading}\n\n"
                    "### 제1조(시행일) 의결을 받은 날부터 시행한다."
                )
                # 부칙 줄이 바로 앞 조문의 본문 끝에 붙지 않아야 한다.
                self.assertEqual(
                    [(a.article_title, a.body, a.is_supplementary) for a in articles],
                    [("목적", "목적을 정한다.", False),
                     ("시행일", "승인을 받은 날부터 시행한다.", True),
                     ("시행일", "의결을 받은 날부터 시행한다.", True)])

    def test_supplement_mention_in_main_text_is_not_a_boundary(self):
        for line in ("연구수당은 부칙 제1조에도 불구하고 종전에 따라 지급한다.",
                     "부칙 제1조에도 불구하고 종전에 따라 지급한다.",
                     "**부칙** 제1조에도 불구하고 종전에 따라 지급한다.",
                     "부칙에서 정하는 바에 따른다.",
                     "종전 규정의 부칙<1995.10.23.>에 따른다."):
            with self.subTest(line=line):
                articles = self.parse(f"제1조(목적) 목적을 정한다.\n{line}\n제2조(정의) 용어를 정한다.")
                self.assertEqual([(a.article, a.is_supplementary) for a in articles],
                                 [("제1조", False), ("제2조", False)])
                self.assertIn(line, articles[0].body)

    def test_pay_regulation_has_one_main_article_per_number(self):
        path = ks.DATA_DIR / "규정_보수규정.md"
        articles, _ = ks.parse_md(path, "규정")
        main = [a for a in articles if not a.is_supplementary]
        self.assertEqual([a.article_title for a in main if a.article == "제1조"], ["목적"])
        self.assertEqual([a.article_title for a in main if a.article == "제2조"], ["적용범위"])
        numbers = [a.article for a in main]
        self.assertEqual(len(numbers), len(set(numbers)))
        self.assertFalse([a.citation for a in articles if "**부칙**" in a.body])

    def test_bold_citations_and_unclosed_markers_stay_in_body(self):
        for line in ("본문 중 **제2조(정의)** 참조", "**제2조(정의)**에 따른다.",
                     "   **제2조(정의)** 들여쓴 인용", "**제2조(정의) 닫히지 않은 강조"):
            with self.subTest(line=line):
                articles = self.parse("제1조(목적)\n" + line)
                self.assertEqual([a.article for a in articles], ["제1조"])
                self.assertEqual(articles[0].body, line.strip())
