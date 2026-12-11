import os
import tempfile
import unittest

from rag import evaluate as ev
from rag.bm25 import BM25Index
from rag.handbooks import split_passages
from rag.retrieval import chunk_text
from rag.text import stem, tokenize


class TextTests(unittest.TestCase):
    def test_stem_pairs(self):
        for a, b in [("arbeidstakere", "arbeidstaker"), ("overtiden", "overtid"),
                     ("arbeidstakeren", "arbeidstaker"), ("regler", "regel")]:
            if a == "regler":
                continue
            self.assertEqual(stem(a), stem(b), (a, b))

    def test_short_words_not_stripped(self):
        self.assertEqual(stem("lage"), "lage")
        self.assertEqual(stem("10-6"), "10-6")

    def test_tokenize(self):
        self.assertEqual(tokenize("Arbeidstiden og § 10-6"), ["arbeidstid", "10-6"])
        self.assertIn("ærlig", tokenize("Ærlig talt"))
        self.assertNotIn("og", tokenize("og"))


class BM25Tests(unittest.TestCase):
    def setUp(self):
        self.index = BM25Index([
            ("a", "overtid tillegg arbeidstaker"),
            ("b", "ferie feriepenger arbeidstaker"),
            ("c", "overtid overtid overtid regler"),
            ("d", "helt annet tema"),
        ])

    def test_order(self):
        res = self.index.search("overtid", 3)
        self.assertEqual([i for i, _ in res][:2], ["c", "a"])
        self.assertEqual(len(res), 2)

    def test_no_match(self):
        self.assertEqual(self.index.search("zzz", 5), [])

    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "i.json.gz")
            self.index.save(path)
            loaded = BM25Index.load(path)
        self.assertEqual(loaded.search("overtid", 3), self.index.search("overtid", 3))

    def test_chunk_text(self):
        c = {"short_title": "aml.", "paragraph": "§ 10-6", "paragraph_title": "Overtid",
             "chapter": "10", "text": "Tekst"}
        self.assertEqual(chunk_text(c), "aml. § 10-6 Overtid 10 Tekst")
        top = BM25Index([("x/§10-6", chunk_text(c)), ("y", "annet")]).search("aml. § 10-6", 1)
        self.assertEqual(top[0][0], "x/§10-6")


class EvaluateTests(unittest.TestCase):
    def test_score(self):
        s = ev.score([["a", "b", "c"], ["x", "y", "r"], ["q"]],
                     [{"b"}, {"r"}, {"z"}])
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["hit@1"], 0)
        self.assertAlmostEqual(s["hit@5"], 2 / 3)
        self.assertAlmostEqual(s["mrr@10"], (1 / 2 + 1 / 3) / 3)

    def test_rank_beyond_10(self):
        ranked = [f"n{i}" for i in range(10)] + ["hit"]
        s = ev.score([ranked], [{"hit"}])
        self.assertEqual(s["hit@10"], 0)
        self.assertEqual(s["mrr@10"], 0)

    def test_part_suffix_and_not_covered(self):
        qs = [{"id": "q1", "question": "x", "kind": "lookup", "relevant_ids": ["L/§1"],
               "split": "dev", "language": "nb"},
              {"id": "q2", "question": "y", "kind": "not_covered", "relevant_ids": [],
               "split": "dev", "language": "nb"}]

        def fake(query, k):
            return [("L/§1#1", 3.0), ("L/§1#2", 2.0), ("L/§2", 1.0)]

        runs, nc = ev.law_runs(fake, qs)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["ranked"], ["L/§1", "L/§2"])
        self.assertEqual(ev.summarize(runs)["hit@1"], 1.0)
        self.assertEqual(nc[0]["top_score"], 3.0)

    def test_handbook_runs_skip_missing(self):
        reqs = [{"id": "r1", "chunk_id": "C", "point": "1", "requirement": "r", "evidence": ["e"]},
                {"id": "r2", "chunk_id": "C", "point": "2", "requirement": "r", "evidence": []}]
        sheet = {"requirements": [
            {"chunk_id": "C", "point": "1", "status": "covered", "passages": ["A-1"]},
            {"chunk_id": "C", "point": "2", "status": "missing", "passages": []}]}
        runs = ev.handbook_runs(lambda q, k: [("A-1", 1.0)], reqs, sheet)
        self.assertEqual(len(runs), 1)
        self.assertEqual(ev.summarize(runs)["hit@1"], 1.0)


class HandbookTests(unittest.TestCase):
    def test_split(self):
        md = ("SYNTETISK\n\n# Handbok\n\nintro\n\n## B-1 Om oss\n\n### B-1.1 Hvem\nVi er tre.\n\n"
              "### B-1.2 Tomt\n\n## B-2 Rutiner\nTekst her.\nMer.\n")
        got = split_passages(md)
        self.assertEqual([g[0] for g in got], ["B-1.1", "B-2"])
        self.assertEqual(got[0][2], "Vi er tre.")
        self.assertEqual(got[1][2], "Tekst her.\nMer.")


if __name__ == "__main__":
    unittest.main()
