import unittest

from rag.judge import judge_answer, judge_results, judge_scores
from tests.test_llm_answering import Fake


class JudgeTests(unittest.TestCase):
    def test_judge_answer_and_retry(self):
        fake = Fake({"verdict": "maybe"}, {"verdict": "contradicts", "reason": "Feil unntak."})
        self.assertEqual(judge_answer("q", "fasit", "svar", fake), {"verdict": "contradicts", "reason": "Feil unntak."})
        self.assertIn("Fasit: fasit", fake.prompts[0][1])
        self.assertEqual(judge_answer("q", "f", "s", Fake({}, {}))["verdict"], "error")

    def test_judge_results_skips_unanswerable_and_refusals(self):
        questions = [{"id": i, "question": "q", "answer": "f", "relevant_ids": rel}
                     for i, rel in (("a", ["X"]), ("b", []), ("c", ["X"]), ("d", ["X"]))]
        results = [{"id": i, "status": "ok", "not_covered": i == "c", "answer": "s"} for i in "abcd"]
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
