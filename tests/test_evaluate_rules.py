import unittest
from unittest.mock import Mock

from rag.rules import extract_requirements, split_clauses
from scripts.evaluate_rules import evaluate, match_requirements


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.text = "## 1 A\nWrite down. Store safely.\n## 2 B\nWrite down."
        self.clauses = split_clauses(self.text, "book")
        self.hand = extract_requirements(self.clauses, "Book", Mock(side_effect=[
            [{"requirement": "A", "quote": "Write down."}, {"requirement": "B", "quote": "Store safely."}],
            [{"requirement": "C", "quote": "Write down."}]]))
        for r, gid in zip(self.hand, "abc"):
            r["id"] = gid
        self.sheet = {"employees": 3, "requirements": [
            {"id": gid, "status": status} for gid, status in zip("abcd", ["covered", "missing"] * 2)]}

    def test_overlapping_quotes_not_double_counted(self):
        broad = {"id": "wide", "chunk_id": "rule:book/1", "law_text": ["down. Store"]}
        narrow = {**broad, "id": "small", "law_text": ["Write"]}
        self.assertEqual(len(match_requirements(self.clauses, self.hand, [broad])), 1)
        self.assertEqual(match_requirements(self.clauses, self.hand, [broad, narrow]),
                         {"a": "small", "b": "wide"})

    def test_status_by_hand_id_and_missing_extractions(self):
        search = Mock()
        search.search.return_value = [("P1", 1)]
        yes = {"status": "covered", "passages": ["P1"]}
        no = {"status": "missing"}
        model = Mock(side_effect=[
            {"requirements": [{"requirement": "X", "quote": "Store safely"},
                              {"requirement": "Y", "quote": "invented"}]},
            [], no, yes, yes, no, yes])
        result = evaluate("book", self.text, self.hand, "Book", self.sheet, search, model)
        self.assertEqual(result["recall"], 1/3)
        self.assertEqual(result["precision"], .5)
        self.assertEqual(result["unquoted_share"], .5)
        self.assertEqual(result["D_extracted"]["accuracy"], 1/3)
        self.assertEqual(result["D_extracted"]["matched_accuracy"], 1)
        self.assertEqual(result["D_hand"]["accuracy"], 1)

    def test_empty_extraction(self):
        search = Mock()
        search.search.return_value = []
        model = Mock(side_effect=[[], []] + [{"status": "missing"}] * 3)
        result = evaluate("book", self.text, self.hand, "Book", self.sheet, search, model)
        self.assertEqual(result["D_extracted"]["accuracy"], 0)
        self.assertIsNone(result["D_extracted"]["matched_accuracy"])
        self.assertEqual(result["precision"], 0)
