"""AI re-review proposals are applied only when the code can verify every part of them.

The fixture follows the 2026-11-20 revision of the AI transformation rules, re-reviewed by hand on
fix/map-review-ai-jobgrade: "AI 위원회" became "인공지능 위원회" and article 10 gained an
ethics, safety and risk policy item.
"""
from copy import deepcopy
from types import SimpleNamespace
import json
import unittest

import koica_search as ks
from regulation_map.ai_review import (
    AuthFailed, ReviewRejected, apply_proposal, ask_claude, claude_command, claude_env, eligible_sources)
from regulation_map.build import ORG
from regulation_map.refresh_snapshots import read_source, refresh
from regulation_map.reviews import apply_reviews, digest

AX = "인공지능전환 업무규정"
DEPT = "인공지능전환실 / 인공지능전환·정보화팀"


def regulation(name, revision, *articles):
    body = "".join(f"### {number}({title}) {text}\n\n" for number, title, text in articles)
    return f"# {name} ({revision})\n\n{body}"


OLD_10 = ("① 위원회는 각호의 사항에 대해 심의한다.\n\n1. AI 전환 추진 전략에 관한 사항\n\n"
          "2. 세부 실행과제 및 이행계획에 관한 사항\n\n3. 부서 간 협업 및 조정에 관한 사항\n\n"
          "4. 그 밖에 AI 전환 추진과 관련하여 위원장에 의해 심의 필요성이 인정된 사항")
NEW_10 = ("위원회는 각 호의 사항을 심의한다. <개정 2026.11.20.>\n\n1. 인공지능 전환 추진 전략에 관한 사항 <개정 2026.11.20.>\n\n"
          "2. 세부 실행과제 및 이행계획에 관한 사항\n\n3. 부서 간 협업 및 조정에 관한 사항\n\n"
          "4. 인공지능 윤리·안전성·신뢰성 및 위험관리와 관한 주요 정책 <개정 2026.11.20.>\n\n"
          "5. 그 밖에 위원장이 필요하다고 인정하는 사항 <개정 2026.11.20.>")
OLD = regulation(AX, "2026.03.31 개정",
                 ("제1조", "목적", "이 규정은 인공지능 전환 업무를 정한다."),
                 ("제7조", "운영", "전사 AI 전환을 위한 중요사항의 심의 및 의결을 위해 AI 위원회를 둔다."),
                 ("제10조", "주요임무", OLD_10))
NEW = regulation(AX, "2026.11.20 개정",
                 ("제1조", "목적", "이 규정은 인공지능 전환 업무를 정한다."),
                 ("제7조", "운영", "전사 인공지능 전환을 위한 중요사항의 심의 및 의결을 위해 인공지능 위원회를 둔다. <개정 2026.11.20.>"),
                 ("제10조", "주요임무", NEW_10))
ORG_TEXT = regulation(ORG, "2026.07.29 개정", ("제1조", "목적", "조직을 정한다."))


def source(name, text):
    return read_source(ks.DATA_DIR / f"규정_{name}.md", text)[1]


def body(text, article):
    return source(AX, text).articles[article][0][1]


# The hand-made re-review of ax_committee, expressed as the answer the model is asked to give.
MANUAL_ANSWER = {"links": [{
    "link_id": "ax_committee", "decision": "keep", "role": "인공지능 위원회",
    "rationale": "인공지능 위원회가 전략·실행과제·부서조정·성과환류와 인공지능 윤리·안전성·위험관리 정책을 심의하는 체계를 연결한다.",
    "condition": "인공지능 위원회 운영에 해당하며, 위원 구성·배제 사유·정족수 등 세부 집행은 제8조 이하 전체 조항을 추가 확인한다.",
    "evidence": [{"article": "제7조", "quote": "인공지능 위원회를 둔다."},
                 {"article": "제10조", "quote": "부서 간 협업 및 조정에 관한 사항"}],
    "priority_reasons": [{"department": DEPT, "duty_id": "d2",
                          "reason": "업무 그대로 인공지능 위원회의 운영(제7조)과 임무(제10조)를 정한다."}],
    "duty_scopes": [{"department": DEPT, "duty_id": "d2",
                     "scope": "업무분장과 인공지능 위원회 관련 조문을 대조한 부분 연결입니다."}],
    "change_summary": "용어가 '인공지능 위원회'로 바뀌고 제10조에 윤리·안전성·위험관리 정책 심의가 추가되어 인용문과 연결 이유를 고쳤습니다."}]}


class AiReviewTests(unittest.TestCase):
    def setUp(self):
        self.departments = [{"id": DEPT, "duties": [{"id": "d2", "title": "인공지능 위원회 운영", "text": "인공지능 위원회 운영"}]}]
        self.tasks = {(DEPT, "d2"): self.departments[0]["duties"][0]}
        self.catalog = {
            "schema_version": 2, "reviewer": "AI 내용검토 · 기관 검토 전", "reviewed_at": "2026-11-06",
            "priority_policy": {}, "organization_source": ORG,
            "source_snapshots": {
                AX: {"sha256": digest(OLD), "revision": "2026.03.31 개정", "read_articles": ["제1조", "제7조", "제10조"]},
                ORG: {"sha256": digest(ORG_TEXT), "revision": "2026.07.29 개정", "read_articles": ["제1조"]}},
            "links": {"ax_committee": {
                "source": AX, "role": "AI 위원회",
                "rationale": "AI 위원회가 전략·실행과제·부서조정·성과환류를 심의하는 체계를 연결한다.",
                "condition": "AI 위원회 운영에 해당하며, 구성·정족수 등 세부 집행은 전체 조항을 추가 확인한다.",
                "evidence": [
                    {"source": AX, "article": "제7조", "title": "운영", "revision": "2026.03.31 개정",
                     "quote": "AI 위원회를 둔다.", "body_sha256": digest(body(OLD, "제7조"))},
                    {"source": AX, "article": "제10조", "title": "주요임무", "revision": "2026.03.31 개정",
                     "quote": "부서 간 협업 및 조정에 관한 사항", "body_sha256": digest(body(OLD, "제10조"))}]}},
            "duty_reviews": [{"department": DEPT, "duty_id": "d2", "duty_sha256": digest("인공지능 위원회 운영"),
                              "link_ids": ["ax_committee"], "scope": "업무분장과 AI 위원회 관련 조문을 대조한 부분 연결입니다.",
                              "gaps": ["세부 집행 기준은 추가 확인"],
                              "priorities": {"ax_committee": {"level": "core", "order": 1,
                                                              "reason": "업무 그대로 AI 위원회의 운영(제7조)과 임무(제10조)를 정한다."}}}],
            "relation_reviews": []}
        self.current = {AX: source(AX, NEW), ORG: source(ORG, ORG_TEXT)}
        self.baselines = {AX: source(AX, OLD)}

    def stale(self, catalog):
        articles, texts = [], {AX: NEW, ORG: ORG_TEXT}
        for name, text in texts.items():
            articles += ks.parse_md(ks.DATA_DIR / f"규정_{name}.md", "규정", text=text)[0]
        return apply_reviews(deepcopy(self.departments), articles, texts, catalog, [])["stale_duties"]

    def apply(self, answer):
        return apply_proposal(self.catalog, AX, self.current[AX], answer, self.tasks)

    def test_changed_cited_body_is_eligible_for_ai_review(self):
        _, report = refresh(self.catalog, self.current, self.baselines, self.departments)
        self.assertEqual(eligible_sources(self.catalog, report, self.current, self.baselines), ([AX], {}))
        _, report = refresh(self.catalog, self.current, {}, self.departments)
        chosen, skipped = eligible_sources(self.catalog, report, self.current, {})
        self.assertEqual(chosen, [])
        self.assertIn("검토 당시 원문", skipped[AX])

    def test_evidence_gap_and_organization_sources_stay_with_people(self):
        self.catalog["duty_reviews"].append({"department": DEPT, "duty_id": "d9", "duty_sha256": "x", "link_ids": [],
                                             "priorities": {}, "outcome": "no_direct_basis", "searched_sources": [AX],
                                             "scope": "", "gaps": ["근거 없음"]})
        _, report = refresh(self.catalog, self.current, self.baselines, self.departments)
        chosen, skipped = eligible_sources(self.catalog, report, self.current, self.baselines)
        self.assertEqual(chosen, [])
        self.assertIn("직접 근거 없음", skipped[AX])

    def test_manual_rereview_answer_reproduces_the_hand_edit(self):
        self.assertEqual(self.stale(self.catalog), 1)
        updated, changes = self.apply(MANUAL_ANSWER)
        link = updated["links"]["ax_committee"]
        self.assertEqual([(e["article"], e["title"], e["revision"], e["quote"]) for e in link["evidence"]],
                         [("제7조", "운영", "2026.11.20 개정", "인공지능 위원회를 둔다."),
                          ("제10조", "주요임무", "2026.11.20 개정", "부서 간 협업 및 조정에 관한 사항")])
        self.assertEqual([e["body_sha256"] for e in link["evidence"]],
                         [digest(body(NEW, "제7조")), digest(body(NEW, "제10조"))])
        self.assertIn("위험관리 정책", link["rationale"])
        self.assertEqual(link["role"], "인공지능 위원회")
        review = updated["duty_reviews"][0]
        self.assertEqual(review["priorities"]["ax_committee"]["level"], "core")
        self.assertIn("인공지능 위원회의 운영", review["priorities"]["ax_committee"]["reason"])
        self.assertIn("인공지능 위원회 관련 조문", review["scope"])
        self.assertEqual(updated["source_snapshots"][AX]["sha256"], digest(NEW))
        self.assertEqual(updated["source_snapshots"][AX]["revision"], "2026.11.20 개정")
        self.assertEqual(updated["reviewer"], "AI 내용검토 · 기관 검토 전")
        self.assertEqual(changes[0]["new_quotes"][0], ("제7조", "인공지능 위원회를 둔다."))
        self.assertEqual(self.stale(updated), 0)
        self.assertEqual(self.catalog["source_snapshots"][AX]["sha256"], digest(OLD), "input must stay unchanged")

    def test_quote_not_copied_from_the_new_body_is_rejected(self):
        answer = deepcopy(MANUAL_ANSWER)
        answer["links"][0]["evidence"][0]["quote"] = "AI 위원회를 둔다."
        with self.assertRaisesRegex(ReviewRejected, "인용문이 그대로 없습니다"):
            self.apply(answer)

    def test_article_outside_reading_scope_is_rejected(self):
        answer = deepcopy(MANUAL_ANSWER)
        answer["links"][0]["evidence"][0]["article"] = "제8조"
        with self.assertRaisesRegex(ReviewRejected, "읽은 조문이 아닙니다"):
            self.apply(answer)

    def test_uncertain_answer_or_missing_parts_leave_the_catalog_alone(self):
        for edit, message in [
            (lambda a: a.update(decision="needs_human"), "사람 판단"),
            (lambda a: a.update(priority_reasons=[]), "확인 순서 이유"),
            (lambda a: a.update(evidence=[]), "근거 인용이 없습니다"),
            (lambda a: a.update(link_id="other"), "연결 목록"),
        ]:
            answer = deepcopy(MANUAL_ANSWER)
            edit(answer["links"][0])
            with self.assertRaisesRegex(ReviewRejected, message):
                self.apply(answer)

    def test_removal_that_empties_a_duty_needs_a_person(self):
        answer = deepcopy(MANUAL_ANSWER)
        answer["links"][0]["decision"] = "remove"
        with self.assertRaisesRegex(ReviewRejected, "연결이 남지 않습니다"):
            self.apply(answer)

    def test_removal_drops_the_link_and_its_relation_note(self):
        review = self.catalog["duty_reviews"][0]
        self.catalog["links"]["other"] = {"source": ORG, "role": "조직", "rationale": "r", "condition": "c", "evidence": [
            {"source": ORG, "article": "제1조", "quote": "조직을 정한다.",
             "body_sha256": digest(source(ORG, ORG_TEXT).articles["제1조"][0][1])}]}
        review["link_ids"].append("other")
        review["priorities"]["other"] = {"level": "supporting", "order": 2, "reason": "조직(제1조)"}
        self.catalog["relation_reviews"] = [{"from": "a", "to": AX, "link_id": "ax_committee", "label": "l", "explanation": "e"}]
        answer = deepcopy(MANUAL_ANSWER)
        answer["links"][0]["decision"] = "remove"
        updated, changes = self.apply(answer)
        self.assertNotIn("ax_committee", updated["links"])
        self.assertEqual(updated["duty_reviews"][0]["link_ids"], ["other"])
        self.assertEqual(updated["relation_reviews"], [])
        self.assertEqual(changes[0]["decision"], "remove")

    def test_structured_answer_is_returned_and_refusal_is_not_applied(self):
        def run(stdout, code=0, stderr=""):
            return lambda command, **_: SimpleNamespace(stdout=stdout, stderr=stderr, returncode=code)
        ok = {"type": "result", "is_error": False, "structured_output": MANUAL_ANSWER,
              "modelUsage": {"claude-opus-5-5": {}}}
        self.assertEqual(ask_claude("prompt", run(json.dumps(ok, ensure_ascii=False))),
                         (MANUAL_ANSWER, "claude-opus-5-5"))
        refused = {"type": "result", "is_error": False, "result": "죄송합니다."}
        with self.assertRaisesRegex(ReviewRejected, "거절 또는 미완료"):
            ask_claude("prompt", run(json.dumps(refused, ensure_ascii=False)))
        broken = {"type": "result", "is_error": True, "api_error_status": 529, "result": "Overloaded"}
        with self.assertRaisesRegex(ReviewRejected, "실행이 실패"):
            ask_claude("prompt", run(json.dumps(broken), code=1))
        with self.assertRaisesRegex(ReviewRejected, "출력을 읽지 못했"):
            ask_claude("prompt", run("", code=1, stderr="Segmentation fault"))

    def test_rejected_credential_is_reported_as_token_renewal(self):
        expired = {"type": "result", "is_error": True, "api_error_status": 401,
                   "api_error_type": "authentication_error",
                   "result": "Failed to authenticate. API Error: 401 OAuth access token is invalid."}
        for stdout, stderr in ((json.dumps(expired), ""), ("", "Not logged in · Please run /login")):
            with self.assertRaisesRegex(AuthFailed, "claude setup-token"):
                ask_claude("prompt", lambda command, **_: SimpleNamespace(
                    stdout=stdout, stderr=stderr, returncode=1))

    def test_subscription_token_is_the_default_credential(self):
        env = claude_env({"CLAUDE_CODE_OAUTH_TOKEN": "oat", "ANTHROPIC_API_KEY": "key", "PATH": "/bin"})
        self.assertEqual(env, {"CLAUDE_CODE_OAUTH_TOKEN": "oat", "PATH": "/bin"})
        self.assertEqual(claude_env({"ANTHROPIC_API_KEY": "key"}), {"ANTHROPIC_API_KEY": "key"})
        command = claude_command()
        self.assertNotIn("--bare", command)  # bare 모드는 구독 토큰을 읽지 않는다
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertEqual(json.loads(command[command.index("--json-schema") + 1])["required"], ["links"])


if __name__ == "__main__":
    unittest.main()
