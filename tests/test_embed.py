import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from rag import evaluate as ev
from rag.embed import EmbeddingIndex, Hybrid, split_windows, windows_for
from scripts.build_embeddings import build

WORDS = ["alfa", "beta", "gamma", "delta"]


class FakeEncoder:
    """One token per word; a text's vector counts which of WORDS it holds."""
    window_tokens = 4

    def token_spans(self, text):
        spans, pos = [], 0
        for w in text.split():
            s = text.index(w, pos)
            spans.append((s, s + len(w)))
            pos = s + len(w)
        return spans

    def encode(self, texts):
        out = np.array([[t.split().count(w) for w in WORDS] for t in texts], dtype=np.float32)
        norm = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norm == 0, 1, norm)


class FixedSearcher:
    def __init__(self, ids):
        self.ids = ids

    def search(self, query, k=10):
        return [(i, 1.0) for i in self.ids][:k]


class WindowTests(unittest.TestCase):
    def test_short_text_is_one_window(self):
        self.assertEqual(split_windows("a b c", [(0, 1), (2, 3), (4, 5)], 4, 1), ["a b c"])

    def test_long_text_overlaps_and_covers_everything(self):
        text = " ".join(f"w{i}" for i in range(10))
        w = windows_for(FakeEncoder(), text, overlap=1)
        self.assertEqual(w[0], "w0 w1 w2 w3")
        self.assertEqual(w[1], "w3 w4 w5 w6")
        self.assertEqual(w[-1].split()[-1], "w9")
        self.assertTrue(all(len(x.split()) <= 4 for x in w))


class SearchTests(unittest.TestCase):
    def items(self):
        return [("a", "alfa alfa"), ("b", "beta beta"), ("long", "gamma gamma gamma gamma delta delta delta delta")]

    def test_ranking_by_cosine(self):
        idx = EmbeddingIndex.from_items(FakeEncoder(), self.items(), overlap=1)
        self.assertEqual([i for i, _ in idx.search("beta", 3)][0], "b")
        self.assertEqual([i for i, _ in idx.search("alfa", 1)], ["a"])

    def test_chunk_scores_by_best_window(self):
        idx = EmbeddingIndex.from_items(FakeEncoder(), self.items(), overlap=0)
        res = dict(idx.search("delta", 3))
        self.assertAlmostEqual(res["long"], 1.0, places=5)  # second window is all delta
        self.assertEqual(idx.search("delta", 1)[0][0], "long")


class HybridTests(unittest.TestCase):
    def test_rrf_arithmetic(self):
        h = Hybrid([FixedSearcher(["x", "y"]), FixedSearcher(["y", "z"])], rrf_k=60)
        res = dict(h.search("q", 3))
        self.assertAlmostEqual(res["y"], 1 / 62 + 1 / 61)
        self.assertAlmostEqual(res["x"], 1 / 61)
        self.assertEqual(h.search("q", 1)[0][0], "y")

    def test_weight_shifts_order(self):
        a, b = FixedSearcher(["x"]), FixedSearcher(["z"])
        self.assertEqual(Hybrid([a, b], [1, 3]).search("q", 1)[0][0], "z")

    def test_runs_through_the_same_scoring(self):
        h = Hybrid([FixedSearcher(["x#1", "y"])])
        q = {"id": "q1", "question": "?", "kind": "direct", "split": "dev", "language": "nb",
             "relevant_ids": ["x"]}
        runs, _ = ev.law_runs(h.search, [q])
        self.assertEqual(ev.summarize(runs)["hit@1"], 1.0)


class BuildTests(unittest.TestCase):
    chunks = [{"id": f"c{i}", "text": t} for i, t in enumerate(
        ["alfa", "beta beta", "gamma gamma gamma gamma delta", "delta", "alfa beta"])]

    def test_build_resume_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            enc = FakeEncoder()
            build(enc, self.chunks[:3], out, "fake", batch_chunks=2, log=lambda m: None)  # partial
            meta = json.loads((out / "meta.json").read_text())
            self.assertEqual(meta["done_chunks"], 3)
            # a different total is refused (settings changed)
            with self.assertRaises(SystemExit):
                build(enc, self.chunks, out, "fake", batch_chunks=2, log=lambda m: None)
            (out / "batch_00001_vec.npy").unlink()  # simulate a stop before batch 1 was saved
            meta["done_batches"], meta["done_chunks"] = 1, 2
            (out / "meta.json").write_text(json.dumps(meta))
            build(enc, self.chunks[:3], out, "fake", batch_chunks=2, log=lambda m: None)  # resumes at batch 1
            idx = EmbeddingIndex.load(out, enc)
            self.assertEqual(len(idx.ids), 3)
            self.assertEqual(idx.search("beta", 1)[0][0], "c1")
            self.assertEqual(idx.search("delta", 1)[0][0], "c2")

    def test_full_build_equals_in_memory_index(self):
        with tempfile.TemporaryDirectory() as d:
            enc = FakeEncoder()
            build(enc, self.chunks, Path(d), "fake", batch_chunks=2, log=lambda m: None)
            disk = EmbeddingIndex.load(d, enc)
            mem = EmbeddingIndex.from_items(enc, [(c["id"], c["text"]) for c in self.chunks])
            self.assertEqual(disk.search("alfa beta", 5)[0][0], mem.search("alfa beta", 5)[0][0])
            self.assertEqual(disk.ids, mem.ids)


if __name__ == "__main__":
    unittest.main()
