import copy
import unittest
from pathlib import Path

from rag import testsets as ts

FIX = Path(__file__).parent / "fixtures" / "testsets"
CHUNK_IDS = {
    "LOV-2005-06-17-62/§10-4",
    "LOV-2005-06-17-62/§10-10",
    "LOV-2005-06-17-62/§3-1",
    "FOR-1996-12-06-1127/§5",
} | {cid for cid, _ in ts.REQUIRED_KEYS}
PASSAGES = ["T-1", "T-2.1", "T-2.2"]


class QuestionTests(unittest.TestCase):
    def setUp(self):
        self.questions = ts.load_questions(FIX / "questions.jsonl")

    def test_load_reads_utf8(self):
        self.assertEqual(len(self.questions), 4)
        self.assertIn("søndagar", self.questions[1]["question"])

    def test_valid_fixture_has_no_errors(self):
        self.assertEqual(ts.validate_questions(self.questions, CHUNK_IDS), [])

    def _errors_after(self, index, **changes):
        qs = copy.deepcopy(self.questions)
        qs[index].update(changes)
        return ts.validate_questions(qs, CHUNK_IDS)

    def test_unknown_chunk_id(self):
        errors = self._errors_after(0, relevant_ids=["LOV-2005-06-17-62/§99-9"])
        self.assertTrue(any("unknown chunk id" in e for e in errors))

    def test_duplicate_question_id(self):
        errors = self._errors_after(1, id="q001")
        self.assertTrue(any("duplicate question id" in e for e in errors))

    def test_bad_language_kind_split(self):
        self.assertTrue(any("bad language" in e for e in self._errors_after(0, language="de")))
        self.assertTrue(any("bad kind" in e for e in self._errors_after(0, kind="trick")))
        self.assertTrue(any("bad split" in e for e in self._errors_after(0, split="train")))

    def test_not_covered_must_have_no_ids(self):
        errors = self._errors_after(3, relevant_ids=["LOV-2005-06-17-62/§10-4"])
        self.assertTrue(any("not_covered" in e for e in errors))

    def test_other_kinds_need_ids(self):
        errors = self._errors_after(0, relevant_ids=[])
        self.assertTrue(any("needs relevant_ids" in e for e in errors))

    def test_missing_field(self):
        qs = copy.deepcopy(self.questions)
        del qs[0]["answer"]
        errors = ts.validate_questions(qs, CHUNK_IDS)
        self.assertTrue(any("missing field 'answer'" in e for e in errors))


class AnswerSheetTests(unittest.TestCase):
    def setUp(self):
        self.sheet = ts.load_answer_sheet(FIX / "answers.json")

    def test_requirement_list_size_and_unique(self):
        self.assertEqual(len(ts.REQUIRED_KEYS), 29)
        self.assertEqual(len(set(ts.REQUIRED_KEYS)), 29)

    def test_valid_fixture_has_no_errors(self):
        self.assertEqual(ts.validate_answer_sheet(self.sheet, PASSAGES, CHUNK_IDS), [])

    def test_personvern_keys_size_and_unique(self):
        self.assertEqual(len(ts.PERSONVERN_KEYS), 28)
        self.assertEqual(len(set(ts.PERSONVERN_KEYS)), 28)

    def test_framework_picks_the_key_list(self):
        sheet = copy.deepcopy(self.sheet)
        sheet["framework"] = "personvern"
        errors = ts.validate_answer_sheet(sheet, PASSAGES, CHUNK_IDS)
        self.assertTrue(any("not in the agreed requirement list" in e for e in errors))
        self.assertTrue(any("missing from the sheet" in e for e in errors))
        sheet["framework"] = "skatt"
        self.assertEqual(ts.validate_answer_sheet(sheet, PASSAGES, CHUNK_IDS), ["sheet: unknown framework 'skatt'"])

    def _errors(self, mutate):
        sheet = copy.deepcopy(self.sheet)
        mutate(sheet)
        return ts.validate_answer_sheet(sheet, PASSAGES, CHUNK_IDS)

    def test_unknown_passage(self):
        errors = self._errors(lambda s: s["requirements"][5].update(passages=["T-9"]))
        self.assertTrue(any("unknown passage id T-9" in e for e in errors))

    def test_missing_with_passages(self):
        errors = self._errors(lambda s: s["requirements"][0].update(passages=["T-1"]))
        self.assertTrue(any("no passages" in e for e in errors))

    def test_covered_without_passages(self):
        errors = self._errors(lambda s: s["requirements"][5].update(passages=[]))
        self.assertTrue(any("needs passages" in e for e in errors))

    def test_partial_needs_note(self):
        errors = self._errors(lambda s: s["requirements"][1].update(note=""))
        self.assertTrue(any("needs a note" in e for e in errors))

    def test_bad_status(self):
        errors = self._errors(lambda s: s["requirements"][5].update(status="done"))
        self.assertTrue(any("bad status" in e for e in errors))

    def test_unknown_chunk_id(self):
        errors = self._errors(lambda s: s["requirements"][5].update(chunk_id="X/§1"))
        self.assertTrue(any("unknown chunk id" in e for e in errors))

    def test_key_not_in_agreed_list(self):
        errors = self._errors(lambda s: s["requirements"][5].update(point="(9) z"))
        self.assertTrue(any("not in the agreed requirement list" in e for e in errors))
        self.assertTrue(any("is missing from the sheet" in e for e in errors))

    def test_dropped_requirement(self):
        errors = self._errors(lambda s: s["requirements"].pop())
        self.assertTrue(any("is missing from the sheet" in e for e in errors))

    def test_duplicate_requirement(self):
        errors = self._errors(lambda s: s["requirements"].append(dict(s["requirements"][5])))
        self.assertTrue(any("duplicate requirement key" in e for e in errors))

    def test_missing_sheet_field(self):
        errors = self._errors(lambda s: s.pop("sector"))
        self.assertTrue(any("missing field 'sector'" in e for e in errors))


class HandbookTests(unittest.TestCase):
    def setUp(self):
        self.text = (FIX / "handbook.md").read_text(encoding="utf-8")

    def test_passage_ids_in_order(self):
        self.assertEqual(ts.handbook_passage_ids(self.text), ["T-1", "T-2.1", "T-2.2"])

    def test_ids_ignore_plain_text_and_unnumbered_headings(self):
        text = "# Tittel\n## 1 Ikke id\nT-5 i vanlig tekst\n### B-4.1.2 Dyp\n"
        self.assertEqual(ts.handbook_passage_ids(text), ["B-4.1.2"])

    def test_validate_handbook_flags_short_text_and_marker(self):
        errors = ts.validate_handbook(self.text)
        self.assertTrue(any("words" in e for e in errors))
        self.assertFalse(any("first line" in e for e in errors))
        errors = ts.validate_handbook("Vanlig tekst uten Eksempel\n## A-1 X\n")
        self.assertTrue(any("first line" in e for e in errors))

    def test_validate_handbook_ok_with_enough_words(self):
        body = self.text + "\n" + "ord " * 1600
        self.assertEqual(ts.validate_handbook(body), [])

    def test_duplicate_passage_ids(self):
        body = self.text + "\n## T-1 Igjen\n" + "ord " * 1600
        self.assertTrue(any("duplicate passage" in e for e in ts.validate_handbook(body)))


if __name__ == "__main__":
    unittest.main()


class RuleListTests(unittest.TestCase):
    DOC = "SYNTETISK EKSEMPEL – oppdiktet standard.\n\n## 4 Krav\n\n### 4.1 Policy\nLedelsen skal ha en policy.\n\n## § 2 Arbeidstid\nArbeidstiden skal ikke overstige 37,5 timer.\n"

    def req(self, **kw):
        r = {"id": "x-01", "chunk_id": "rule:doc/4.1", "point": "4.1", "citation": "Doc 4.1",
             "law_text": ["Ledelsen skal ha en policy"], "requirement": "R", "evidence": [],
             "applies_when": None, "url": None}
        r.update(kw)
        return r

    def test_clause_texts(self):
        clauses = ts.rule_clause_texts(self.DOC)
        self.assertEqual(clauses["4.1"], "Ledelsen skal ha en policy.")
        self.assertEqual(clauses["§ 2"], "Arbeidstiden skal ikke overstige 37,5 timer.")

    def test_valid_list(self):
        reqs = [self.req(), self.req(id="x-02", chunk_id="rule:doc/§2", point="§ 2",
                                     law_text=["skal ikke overstige 37,5 timer"])]
        self.assertEqual(ts.validate_rule_list("doc", self.DOC, reqs), [])

    def test_flags_quote_not_in_clause_and_bad_chunk_id(self):
        errors = ts.validate_rule_list("doc", self.DOC, [self.req(law_text=["finnes ikke"], chunk_id="rule:doc/9")])
        self.assertTrue(any("quote not found" in e for e in errors))
        self.assertTrue(any("chunk_id" in e for e in errors))

    def test_rule_sheet(self):
        lists = {"doc": [self.req()]}
        sheet = {"handbook": "D", "company": "X", "employees": 1, "sector": "s", "sources": ["doc"],
                 "requirements": [{"id": "x-01", "chunk_id": "rule:doc/4.1", "point": "4.1",
                                   "status": "covered", "passages": ["D-1.1"], "note": ""}]}
        self.assertEqual(ts.validate_rule_sheet(sheet, ["D-1.1"], lists), [])
        sheet["requirements"][0]["status"] = "missing"
        self.assertTrue(ts.validate_rule_sheet(sheet, ["D-1.1"], lists))
