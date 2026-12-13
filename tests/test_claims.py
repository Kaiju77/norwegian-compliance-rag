import unittest

from rag.answer import answer_question, check_claims, find_quote, ledd_words, split_ledd
from rag.judge import judge_answer, judge_results, judge_scores
from tests.test_llm_answering import CHUNKS, ChunkSearcher, Fake

NOTICE = ("(1) Hvis ikke annet er skriftlig avtalt, gjelder en gjensidig oppsigelsesfrist på én måned. "
          "Før oppsigelse kan avtale om kortere oppsigelsesfrist bare inngås med tillitsvalgte.\n"
          "(2) Har arbeidstakeren vært ansatt i minst 10 år sammenhengende i samme virksomhet, "
          "er den gjensidige oppsigelsesfristen minst tre måneder.\n"
          "(3) Etter fylte 60 år skal oppsigelsesfristen være minst seks måneder.")


class QuoteTests(unittest.TestCase):
    def test_split_ledd(self):
        parts = split_ledd(NOTICE)
        self.assertEqual(sorted(parts), [1, 2, 3])
        self.assertTrue(parts[2].startswith("(2) Har"))
        self.assertEqual(split_ledd("Ingen ledd her."), {None: "Ingen ledd her."})
        self.assertEqual(split_ledd("rest av ledd\n(4) Nytt ledd."), {None: "rest av ledd\n", 4: "(4) Nytt ledd."})

    def test_quote_found_in_its_ledd(self):
        self.assertEqual(find_quote(NOTICE, "oppsigelsesfristen minst tre måneder"), 2)
        self.assertEqual(find_quote(NOTICE, "avtale om kortere oppsigelsesfrist bare inngås"), 1)

    def test_quote_normalised(self):
        self.assertEqual(find_quote(NOTICE, "  Den GJENSIDIGE  oppsigelsesfristen minst tre måneder. "), 2)
        self.assertEqual(find_quote("(1) Det heter «verneombud» her.", 'heter "verneombud" her'), 1)

    def test_cut_quote_must_stay_in_one_ledd(self):
        self.assertEqual(find_quote(NOTICE, "Har arbeidstakeren vært ansatt ... minst tre måneder"), 2)
        self.assertIs(find_quote(NOTICE, "gjensidig oppsigelsesfrist på én måned ... minst seks måneder"), False)

    def test_missing_or_too_short_quote(self):
        self.assertIs(find_quote(NOTICE, "minst fire måneder"), False)
        self.assertIs(find_quote(NOTICE, "tre måneder"), False)  # under three words
        self.assertIs(find_quote(NOTICE, "..."), False)

    def test_ledd_words(self):
        self.assertEqual(ledd_words([2]), "andre ledd")
        self.assertEqual(ledd_words([3, 1, 1]), "første og tredje ledd")
        self.assertEqual(ledd_words([1, 2, 3]), "første, andre og tredje ledd")
        self.assertEqual(ledd_words([14]), "(14) ledd")
        self.assertEqual(ledd_words([]), "")

    def test_check_claims(self):
        shown = {"A": {"text": NOTICE}, "B": {"text": "Skip har egne regler om oppsigelse av sjøfolk."},
                 "C": {"text": "Tekst om noe helt annet her."}, "D": {"text": "Enda en kilde med tekst."}}
        claims = [
            {"source": "A", "ledd": 2, "quote": "minst tre måneder"},
            {"source": "B", "ledd": None, "quote": "en regel som ikke står der"},
            {"source": "[A]", "ledd": 3, "quote": "minst seks måneder"},
            {"source": "Z", "ledd": 1, "quote": "hva som helst her"},
            {"source": "C", "quote": "om noe helt annet"},
            {"source": "D", "quote": "en kilde med"},
            {"source": "B", "quote": "Skip har egne regler"},
            "ikke et objekt",
        ]
        sources, ledd, dropped = check_claims(claims, shown)
        self.assertEqual(sources, ["A", "C", "D"])
        self.assertEqual(ledd, {"A": [2, 3], "C": [], "D": []})
        whys = [d["why"] for d in dropped]
        self.assertEqual(whys, ["quote not in source", "source not shown", "more than 3 sources", "not an object"])


def claims_reply(*claims, not_covered=False):
    return {"answer": "Svar", "not_covered": not_covered,
            "claims": [{"source": s, "ledd": n, "quote": q} for s, n, q in claims]}


class AnswerClaimTests(unittest.TestCase):
    def test_citation_names_the_ledd(self):
        res = answer_question("q", ChunkSearcher(), CHUNKS,
                              Fake(claims_reply(("L/§2#2", 1, "fristen minst tre måneder"))))
        self.assertEqual(res["sources"], ["L/§2#2"])
        # The model said ledd 1, but the quote stands in ledd 2: the found ledd is used.
        self.assertEqual(res["citations"][0]["citation"], "Loven § 2 (del 2) andre ledd")
        self.assertEqual(res["citations"][0]["ledd"], [2])
        self.assertEqual(res["citations"][0]["url"], "u2")
        self.assertFalse(res["retried"])
        self.assertFalse(res["unverified"])

    def test_unverified_claim_dropped_others_kept(self):
        res = answer_question("q", ChunkSearcher(), CHUNKS, Fake(claims_reply(
            ("L/§1", None, "om arbeidstid for alle"), ("L/§2#2", 2, "fristen er seks måneder her"))))
        self.assertEqual(res["sources"], ["L/§1"])
        self.assertEqual(res["citations"][0]["citation"], "Loven § 1")
        self.assertEqual(res["dropped_claims"][0]["why"], "quote not in source")

    def test_retry_when_no_quote_verifies(self):
        fake = Fake(claims_reply(("L/§1", None, "noe som ikke står der")),
                    claims_reply(("L/§1", None, "Tekst en om arbeidstid")))
        res = answer_question("q", ChunkSearcher(), CHUNKS, fake)
        self.assertEqual(len(fake.prompts), 2)
        self.assertIn("ordrett", fake.prompts[1][1])
        self.assertTrue(res["retried"])
        self.assertFalse(res["unverified"])
        self.assertEqual(res["sources"], ["L/§1"])

    def test_fallback_keeps_shown_sources_flagged(self):
        bad = claims_reply(("L/§1", None, "noe som ikke står der"), ("L/§9", None, "heller ikke her nei"))
        res = answer_question("q", ChunkSearcher(), CHUNKS, Fake(bad, bad))
        self.assertTrue(res["unverified"])
        self.assertEqual(res["sources"], ["L/§1"])
        self.assertEqual(res["dropped"], ["L/§9"])
        self.assertFalse(res["not_covered"])

    def test_not_covered_does_not_retry(self):
        fake = Fake(claims_reply(not_covered=True))
        res = answer_question("q", ChunkSearcher(), CHUNKS, fake)
        self.assertEqual(len(fake.prompts), 1)
        self.assertTrue(res["not_covered"])
        self.assertEqual(res["sources"], [])

    def test_prompt_asks_for_ledd_and_quotes(self):
        fake = Fake(claims_reply(("L/§1", None, "om arbeidstid for alle")))
        answer_question("q", ChunkSearcher(), CHUNKS, fake)
        system = fake.prompts[0][0]
        for text in ("claims", "ordrett sitat", "bare det leddet det står i", "høyst tre kilder"):
            self.assertIn(text, system)


class JudgeTests(unittest.TestCase):
    def test_judge_answer_and_retry(self):
        fake = Fake({"verdict": "maybe"}, {"verdict": "contradicts", "reason": "Feil unntak."})
        self.assertEqual(judge_answer("q", "fasit", "svar", fake), {"verdict": "contradicts", "reason": "Feil unntak."})
        self.assertIn("Fasit: fasit", fake.prompts[0][1])
        self.assertEqual(judge_answer("q", "f", "s", Fake({}, {}))["verdict"], "error")

    def test_judge_results_skips_unanswerable_and_refusals(self):
        questions = [{"id": "a", "question": "q", "answer": "f", "relevant_ids": ["X"]},
                     {"id": "b", "question": "q", "answer": "f", "relevant_ids": []},
                     {"id": "c", "question": "q", "answer": "f", "relevant_ids": ["X"]},
                     {"id": "d", "question": "q", "answer": "f", "relevant_ids": ["X"]}]
        results = [{"id": "a", "status": "ok", "not_covered": False, "answer": "s"},
                   {"id": "b", "status": "ok", "not_covered": False, "answer": "s"},
                   {"id": "c", "status": "ok", "not_covered": True, "answer": "s"},
                   {"id": "d", "status": "ok", "not_covered": False, "answer": "s"}]
        fake = Fake({"verdict": "agrees"}, {"verdict": "partial"})
        s = judge_results(results, questions, fake)
        self.assertEqual(len(fake.prompts), 2)
        self.assertEqual(results[0]["judge"]["verdict"], "agrees")
        self.assertNotIn("judge", results[1])
        self.assertEqual(s, {"judged": 2, "errors": 0, "agrees": 0.5, "partial": 0.5, "contradicts": 0.0})

    def test_scores_leave_errors_out(self):
        s = judge_scores([{"verdict": "agrees"}, {"verdict": "error"}])
        self.assertEqual((s["judged"], s["errors"], s["agrees"]), (1, 1, 1.0))


if __name__ == "__main__":
    unittest.main()
