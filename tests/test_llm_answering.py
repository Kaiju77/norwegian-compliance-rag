import json
import unittest

from rag import evaluate as ev
from rag.answer import answer_question, build_prompt as answer_prompt
from rag.gapcheck import check_handbook
from rag.llm import BadAnswer, OllamaChat, ask_checked, parse_json_object

HANDBOOK = """# Handbok
## X-1 Mål
Vi har skriftlige HMS-mål hvert år.
## X-2 Opplæring
Alle nyansatte får opplæring.
"""
REQS = [
    {"id": "r1", "chunk_id": "L/§1", "point": "(1)", "citation": "lov § 1", "url": "u1",
     "law_text": ["sette mål"], "requirement": "Mål finnes.", "evidence": ["HMS-mål"], "applies_when": None},
    {"id": "r2", "chunk_id": "L/§2", "point": "(1)", "citation": "lov § 2", "url": "u2",
     "law_text": ["verneombud"], "requirement": "Verneombud.", "evidence": ["verneombud"],
     "applies_when": {"min_employees": 50, "note": "x"}},
]


class FakeSearcher:
    def search(self, query, k=10):
        return [("X-1", 1.0), ("X-2", 0.5), ("X-9", 0.1)][:k]


class Fake:
    """Returns the queued replies in order (a reply may be an Exception) and records prompts."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, system, user):
        self.prompts.append((system, user))
        if not self.replies:  # e.g. the ledd check after an answer, when a test queues none
            raise BadAnswer("no reply queued")
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class LlmTests(unittest.TestCase):
    def test_request_body(self):
        body = OllamaChat("m", num_ctx=4096).build_body("sys", "usr")
        self.assertEqual(body["model"], "m")
        self.assertFalse(body["stream"])
        self.assertEqual(body["format"], "json")
        self.assertIs(body["think"], False)
        self.assertEqual(body["options"], {"temperature": 0, "num_ctx": 4096})
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        json.dumps(body)

    def test_parse(self):
        self.assertEqual(parse_json_object('{"a": 1}'), {"a": 1})
        for bad in ("nope", "[1]", ""):
            with self.assertRaises(BadAnswer):
                parse_json_object(bad)

    def test_retry_then_ok(self):
        fake = Fake(BadAnswer("x"), {"v": 1})
        self.assertEqual(ask_checked(fake, "s", "u", lambda r: None), ({"v": 1}, None))

    def test_retry_then_error(self):
        fake = Fake({"v": 0}, {"v": 0})
        reply, err = ask_checked(fake, "s", "u", lambda r: "bad shape")
        self.assertIsNone(reply)
        self.assertEqual(err, "bad shape")
        self.assertEqual(len(fake.prompts), 2)


class GapCheckTests(unittest.TestCase):
    def test_progress_includes_skipped_requirements_without_changing_report(self):
        reply = {"status": "missing", "passages": [], "reason": "Ingen treff"}
        seen = []
        report = check_handbook(HANDBOOK, {"employees": 10}, REQS, FakeSearcher(), Fake(reply),
                                k=2, on_finding=seen.append)
        self.assertEqual(report, self.run_check(reply)[0])
        self.assertEqual(seen, report["findings"])
        self.assertEqual(len(seen), len(REQS))

    def run_check(self, *replies, employees=10):
        fake = Fake(*replies)
        report = check_handbook(HANDBOOK, {"employees": employees}, REQS, FakeSearcher(), fake, k=2)
        return report, fake

    def test_prompt_has_citation_law_text_and_passage_ids_and_na_skips_model(self):
        report, fake = self.run_check({"status": "covered", "passages": ["X-1"], "reason": "ok"})
        self.assertEqual(len(fake.prompts), 1)  # r2 does not apply with 10 employees
        user = fake.prompts[0][1]
        for text in ("lov § 1", "sette mål", "HMS-mål", "[X-1]", "[X-2]", "Vi har skriftlige"):
            self.assertIn(text, user)
        self.assertNotIn("[X-9]", user)  # k=2
        self.assertEqual([f["status"] for f in report["findings"]], ["covered", "not_applicable"])
        f = report["findings"][0]
        self.assertEqual(f["passages"], [{"id": "X-1", "heading": "X-1 Mål"}])
        self.assertEqual((f["req_id"], f["chunk_id"], f["citation"], f["url"]), ("r1", "L/§1", "lov § 1", "u1"))
        self.assertEqual(f["law_text"], ["sette mål"])

    def test_unknown_passage_ids_dropped(self):
        report, _ = self.run_check({"status": "covered", "passages": ["X-1", "X-7"], "reason": ""})
        f = report["findings"][0]
        self.assertEqual([p["id"] for p in f["passages"]], ["X-1"])
        self.assertEqual(f["dropped"], ["X-7"])

    def test_covered_without_valid_passage_becomes_partial(self):
        report, _ = self.run_check({"status": "covered", "passages": ["X-7"], "reason": ""})
        f = report["findings"][0]
        self.assertEqual(f["status"], "partial")
        self.assertTrue(f["flags"])
        self.assertEqual(f["passages"], [])

    def test_missing_keeps_no_passages(self):
        report, _ = self.run_check({"status": "missing", "passages": ["X-1"], "reason": ""})
        self.assertEqual(report["findings"][0]["status"], "missing")
        self.assertEqual(report["findings"][0]["passages"], [])

    def test_bad_json_retries_then_error(self):
        report, fake = self.run_check(BadAnswer("x"), {"status": "maybe"})
        self.assertEqual(report["findings"][0]["status"], "error")
        self.assertEqual(len(fake.prompts), 2)

    def test_all_requirements_apply_with_enough_employees(self):
        ok = {"status": "missing", "passages": [], "reason": ""}
        report, fake = self.run_check(ok, ok, employees=60)
        self.assertEqual(len(fake.prompts), 2)


class GapScoreTests(unittest.TestCase):
    def test_hand_worked(self):
        def f(rid, status, passages=()):
            return {"req_id": rid, "chunk_id": rid, "point": "p", "status": status,
                    "passages": [{"id": p, "heading": ""} for p in passages]}
        report = {"findings": [f("a", "covered", ["P1"]), f("b", "missing"), f("c", "partial", ["P3", "P9"]),
                               f("d", "covered", ["P4"]), f("e", "error"), f("n", "covered")]}
        sheet = {"requirements": [
            {"chunk_id": "a", "point": "p", "status": "covered", "passages": ["P1"]},
            {"chunk_id": "b", "point": "p", "status": "missing", "passages": []},
            {"chunk_id": "c", "point": "p", "status": "partial", "passages": ["P3"]},
            {"chunk_id": "d", "point": "p", "status": "partial", "passages": ["P4"]},
            {"chunk_id": "e", "point": "p", "status": "missing", "passages": []},
            {"chunk_id": "n", "point": "p", "status": "not_applicable", "passages": []},
        ]}
        s = ev.gap_scores(report, sheet)
        self.assertEqual(s["n"], 5)
        self.assertAlmostEqual(s["accuracy"], 3 / 5)  # a, b, c right
        self.assertEqual(s["gaps_gold"], 4)           # b c d e
        self.assertEqual(s["gaps_predicted"], 2)      # b c
        self.assertAlmostEqual(s["gap_recall"], 2 / 4)
        self.assertAlmostEqual(s["gap_precision"], 1.0)
        self.assertEqual(s["confusion"]["partial"]["covered"], 1)
        self.assertEqual(s["confusion"]["missing"]["error"], 1)
        # cited for covered/partial items: a:1 ok, c:2 (1 ok), d:1 ok -> 3 ok of 4 cited, gold 3
        self.assertAlmostEqual(s["passage_precision"], 3 / 4)
        self.assertAlmostEqual(s["passage_recall"], 3 / 3)
        self.assertEqual(s["errors"], 1)


CHUNKS = {
    "L/§1": {"id": "L/§1", "short_title": "Loven", "paragraph": "§ 1", "text": "Tekst en.", "url": "u"},
    "L/§2#2": {"id": "L/§2#2", "short_title": "Loven", "paragraph": "§ 2", "part": 2, "text": "Tekst to.", "url": "u2"},
}


class ChunkSearcher:
    def search(self, query, k=10):
        return [("L/§1", 1.0), ("L/§2#2", 0.9), ("L/§3", 0.8)][:k]


class AnswerTests(unittest.TestCase):
    def test_prompt_and_citations(self):
        fake = Fake({"answer": "Svar", "sources": ["L/§2#2"], "not_covered": False})
        res = answer_question("Spørsmål?", ChunkSearcher(), CHUNKS, fake)
        user = fake.prompts[0][1]
        for text in ("Spørsmål?", "[L/§1] Loven § 1", "[L/§2#2] Loven § 2 (del 2)", "Tekst to."):
            self.assertIn(text, user)
        self.assertEqual(res["sources"], ["L/§2#2"])
        self.assertEqual(res["citations"][0]["url"], "u2")
        self.assertFalse(res["not_covered"])

    def test_unknown_source_dropped_and_no_source_means_not_covered(self):
        fake = Fake({"answer": "Svar", "sources": ["L/§9"], "not_covered": False})
        res = answer_question("q", ChunkSearcher(), CHUNKS, fake)
        self.assertEqual(res["dropped"], ["L/§9"])
        self.assertTrue(res["not_covered"])
        self.assertEqual(res["sources"], [])

    def test_not_covered_flag(self):
        fake = Fake({"answer": "Dekkes ikke", "sources": ["L/§1"], "not_covered": True})
        res = answer_question("q", ChunkSearcher(), CHUNKS, fake)
        self.assertTrue(res["not_covered"])
        self.assertEqual(res["sources"], [])

    def test_language_line_last_in_prompt(self):
        for question, line in (("Hvor lenge varer permisjonen?", "Skriv svaret på bokmål."),
                               ("Kor lenge varer permisjonen? Eg ikkje veit.", "Skriv svaret på nynorsk."),
                               ("What is the notice period for an employee?", "Write the answer in English.")):
            fake = Fake({"query": "oppsigelsestid"}, {"answer": "a", "sources": ["L/§1"], "not_covered": False})
            answer_question(question, ChunkSearcher(), CHUNKS, fake)
            self.assertTrue(fake.prompts[-1][1].endswith(line), question)

    def test_bokmal_question_one_call_no_rewrite(self):
        fake = Fake({"answer": "a", "sources": ["L/§1"], "not_covered": False})
        res = answer_question("Hvor mange timer kan man arbeide?", ChunkSearcher(), CHUNKS, fake, check=False)
        self.assertEqual(len(fake.prompts), 1)
        self.assertIsNone(res["search_query"])

    def test_english_question_rewrites_and_fuses(self):
        seen = []

        class Searcher:
            def search(self, query, k=10):
                seen.append(query)
                if query == "What is the notice period for an employee?":
                    return [("L/§1", 1.0), ("L/§3", 0.9)]
                return [("L/§2#2", 1.0), ("L/§1", 0.9)]

        fake = Fake({"query": "oppsigelsestid for arbeidstaker"},
                    {"answer": "a", "sources": ["L/§2#2"], "not_covered": False})
        res = answer_question("What is the notice period for an employee?", Searcher(), CHUNKS, fake, k=2, check=False)
        self.assertEqual(len(fake.prompts), 2)
        self.assertEqual(seen, ["What is the notice period for an employee?", "oppsigelsestid for arbeidstaker"])
        self.assertEqual(res["search_query"], "oppsigelsestid for arbeidstaker")
        self.assertEqual(res["shown"], ["L/§1", "L/§2#2"])  # L/§1 is in both lists, so it comes first
        self.assertIn("bokmål", fake.prompts[0][0])

    def test_failed_rewrite_falls_back_to_original(self):
        fake = Fake({"x": 1}, {"x": 1}, {"answer": "a", "sources": ["L/§1"], "not_covered": False})
        res = answer_question("What is the notice period for an employee?", ChunkSearcher(), CHUNKS, fake)
        self.assertIsNone(res["search_query"])
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["shown"], ["L/§1", "L/§2#2"])

    def test_rewrite_can_be_switched_off(self):
        fake = Fake({"answer": "a", "sources": ["L/§1"], "not_covered": False})
        res = answer_question("What is the notice period for an employee?", ChunkSearcher(), CHUNKS, fake,
                              rewrite=False, check=False)
        self.assertEqual(len(fake.prompts), 1)
        self.assertIsNone(res["search_query"])

    def test_error(self):
        res = answer_question("q", ChunkSearcher(), CHUNKS, Fake({"x": 1}, {"x": 1}))
        self.assertEqual(res["status"], "error")


class GapReasonTests(unittest.TestCase):
    def test_not_applicable_has_reason(self):
        res = check_handbook(HANDBOOK, {"employees": 4}, REQS, FakeSearcher(), Fake({"status": "missing", "passages": [], "reason": "x"}))
        f = [x for x in res["findings"] if x["status"] == "not_applicable"][0]
        self.assertEqual(f["reason"], "Gjelder bare virksomheter med minst 50 arbeidstakere (virksomheten har 4).")


class AnswerScoreTests(unittest.TestCase):
    def test_hand_worked(self):
        def r(sources, nc=False, status="ok"):
            return {"status": status, "sources": sources, "not_covered": nc}
        questions = [
            {"kind": "lookup", "relevant_ids": ["A/§1"]},
            {"kind": "lookup", "relevant_ids": ["A/§2"]},
            {"kind": "multi", "relevant_ids": ["A/§3"]},
            {"kind": "not_covered", "relevant_ids": []},
            {"kind": "not_covered", "relevant_ids": []},
        ]
        results = [r(["A/§1#2", "B/§1"]), r([], nc=True), r(["A/§3"]), r([], nc=True), r(["A/§1"])]
        s = ev.answer_scores(results, questions)
        self.assertEqual(s["answerable"], 3)
        self.assertAlmostEqual(s["citation_hit"], 2 / 3)
        self.assertAlmostEqual(s["citation_precision"], 2 / 3)  # cited 3, ok 2
        self.assertAlmostEqual(s["not_covered_recall"], 1 / 2)
        self.assertAlmostEqual(s["not_covered_precision"], 1 / 2)  # said 2 (q2, q4), truth 1 of them... tp=1


class BracketTests(unittest.TestCase):
    def test_brackets_around_ids_are_ignored(self):
        res = answer_question("q", ChunkSearcher(), CHUNKS, Fake({"answer": "a", "sources": ["[L/§1]"], "not_covered": False}))
        self.assertEqual(res["sources"], ["L/§1"])
        report = check_handbook(HANDBOOK, {"employees": 10}, REQS[:1], FakeSearcher(),
                                Fake({"status": "covered", "passages": ["[X-1]"], "reason": ""}))
        self.assertEqual(report["findings"][0]["passages"][0]["id"], "X-1")


if __name__ == "__main__":
    unittest.main()


class CoreLawTests(unittest.TestCase):
    def test_core_first_moves_other_laws_to_see_also(self):
        from rag.answer import core_first
        self.assertEqual(core_first(["S/§1", "A/§5", "B/§2", "A/§6"], core_docs=("A", "B")),
                         (["A/§5", "B/§2", "A/§6"], ["S/§1"]))
        self.assertEqual(core_first(["S/§1", "T/§2"], core_docs=("A",)), (["S/§1", "T/§2"], []))
        self.assertEqual(core_first([], core_docs=("A",)), ([], []))

    def test_answer_cites_core_and_lists_sector_law_as_see_also(self):
        chunks = {"LOV-2013-06-21-102/§1": {"id": "LOV-2013-06-21-102/§1", "short_title": "Skipsarbeidsloven",
                                            "paragraph": "§ 1", "text": "Skip.", "url": "s"},
                  "LOV-2005-06-17-62/§10-4": {"id": "LOV-2005-06-17-62/§10-4", "short_title": "Arbeidsmiljøloven",
                                              "paragraph": "§ 10-4", "text": "Ni timer.", "url": "a"}}

        class Searcher:
            def search(self, query, k=10):
                return [("LOV-2013-06-21-102/§1", 1.0), ("LOV-2005-06-17-62/§10-4", 0.9)]

        both = {"answer": "a", "sources": ["LOV-2013-06-21-102/§1", "LOV-2005-06-17-62/§10-4"], "not_covered": False}
        fake = Fake(both)
        res = answer_question("Hvor lenge?", Searcher(), chunks, fake)
        self.assertEqual(res["sources"], ["LOV-2005-06-17-62/§10-4"])
        self.assertEqual([c["citation"] for c in res["citations"]], ["Arbeidsmiljøloven § 10-4"])
        self.assertEqual(res["see_also"], [{"id": "LOV-2013-06-21-102/§1", "citation": "Skipsarbeidsloven § 1",
                                            "url": "s"}])
        self.assertIn("bare det leddet det står i", fake.prompts[0][0])
        off = answer_question("Hvor lenge?", Searcher(), chunks, Fake(both), core=False)
        self.assertEqual(len(off["sources"]), 2)
        self.assertEqual(off["see_also"], [])

    def test_ledd_check_replaces_answer_and_keeps_sources(self):
        first = {"answer": "Tre måneder, med mindre annet er avtalt.", "sources": ["L/§1"], "not_covered": False}
        fixed = {"ok": False, "problem": "unntaket står i første ledd", "answer": "Tre måneder."}
        fake = Fake(first, fixed)
        res = answer_question("Hvor lang er fristen?", ChunkSearcher(), CHUNKS, fake)
        self.assertEqual(res["answer"], "Tre måneder.")
        self.assertEqual(res["sources"], ["L/§1"])
        self.assertEqual(res["check"], {"changed": True, "problem": "unntaket står i første ledd"})
        system, user = fake.prompts[1]
        self.assertIn("ledd", system)
        self.assertIn("Tekst en.", user)
        self.assertIn("med mindre annet er avtalt", user)

    def test_ledd_check_ok_or_failed_keeps_answer(self):
        first = {"answer": "Tre måneder etter loven.", "sources": ["L/§1"], "not_covered": False}
        res = answer_question("Hvor lang er fristen?", ChunkSearcher(), CHUNKS,
                              Fake(first, {"ok": True, "problem": "", "answer": ""}))
        self.assertEqual((res["answer"], res["check"]), ("Tre måneder etter loven.", {"changed": False, "problem": ""}))
        res = answer_question("Hvor lang er fristen?", ChunkSearcher(), CHUNKS, Fake(first, {"x": 1}, {"x": 1}))
        self.assertEqual(res["answer"], "Tre måneder etter loven.")
        self.assertFalse(res["check"]["changed"])
        self.assertIn("error", res["check"])

    def test_ledd_check_may_only_delete(self):
        first = {"answer": "At least three months under the Act.", "sources": ["L/§1"], "not_covered": False}
        for text in ("At least three months unless agreed under the Act.", "Minst tre måneder etter loven."):
            res = answer_question("What is the notice period for an employee?", ChunkSearcher(), CHUNKS,
                                  Fake(first, {"ok": False, "problem": "p", "answer": text}), rewrite=False)
            self.assertEqual(res["answer"], "At least three months under the Act.")
            self.assertFalse(res["check"]["changed"])
        same = answer_question("What is the notice period for an employee?", ChunkSearcher(), CHUNKS,
                               Fake(first, {"ok": False, "problem": "p", "answer": " At least three  months under the Act. "}),
                               rewrite=False)
        self.assertEqual(same["check"], {"changed": False, "problem": "p"})
        cut = answer_question("What is the notice period for an employee?", ChunkSearcher(), CHUNKS,
                              Fake(first, {"ok": False, "problem": "p", "answer": "At least three months under"}),
                              rewrite=False)
        self.assertEqual((cut["answer"], cut["check"]["changed"]), ("At least three months under", True))


    def test_ledd_check_skipped_when_not_covered(self):
        fake = Fake({"answer": "Kildene dekker ikke.", "sources": [], "not_covered": True})
        res = answer_question("Hvor lang er fristen?", ChunkSearcher(), CHUNKS, fake)
        self.assertEqual(len(fake.prompts), 1)
        self.assertNotIn("check", res)

    def test_core_slots_keep_order(self):
        from rag.answer import prefer_core
        hits = [("S/§1", .9), ("S/§2", .8), ("A/§5", .7), ("S/§3", .6), ("A/§6", .5), ("A/§7", .4)]
        self.assertEqual(prefer_core(hits, 3, slots=2, core_docs=("A",)), [("S/§1", .9), ("A/§5", .7), ("A/§6", .5)])

    def test_no_core_chunks_means_plain_top_k(self):
        from rag.answer import prefer_core
        hits = [("S/§1", .9), ("S/§2", .8), ("S/§3", .7)]
        self.assertEqual(prefer_core(hits, 2, core_docs=("A",)), hits[:2])

    def test_many_core_chunks_fill_normally(self):
        from rag.answer import prefer_core
        hits = [("A/§1", .9), ("A/§2", .8), ("S/§1", .7), ("A/§3", .6)]
        self.assertEqual(prefer_core(hits, 3, slots=2, core_docs=("A",)), hits[:3])
