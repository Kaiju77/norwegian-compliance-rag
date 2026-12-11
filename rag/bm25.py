"""A small BM25 index over an inverted index. Standard library only."""

import gzip
import json
import math
from collections import Counter

from rag.text import tokenize


class BM25Index:
    def __init__(self, docs=None, k1=1.2, b=0.75):
        """docs: iterable of (doc_id, text)."""
        self.k1 = k1
        self.b = b
        self.ids = []
        self.lengths = []
        self.postings = {}  # term -> list of [doc_index, term_frequency]
        for doc_id, text in docs or ():
            idx = len(self.ids)
            self.ids.append(doc_id)
            tokens = tokenize(text)
            self.lengths.append(len(tokens))
            for term, tf in Counter(tokens).items():
                self.postings.setdefault(term, []).append([idx, tf])
        self._finish()

    def _finish(self):
        n = len(self.ids)
        self.avgdl = (sum(self.lengths) / n) if n else 0.0
        self.idf = {}
        for term, plist in self.postings.items():
            df = len(plist)
            self.idf[term] = math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, query, k=10):
        scores = {}
        for term in set(tokenize(query)):
            plist = self.postings.get(term)
            if not plist:
                continue
            idf = self.idf[term]
            for idx, tf in plist:
                norm = 1 - self.b + self.b * self.lengths[idx] / self.avgdl
                scores[idx] = scores.get(idx, 0.0) + idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
        top = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
        return [(self.ids[i], s) for i, s in top]

    def save(self, path):
        data = {"k1": self.k1, "b": self.b, "ids": self.ids,
                "lengths": self.lengths, "postings": self.postings}
        with gzip.open(path, "wt", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def load(cls, path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
        index = cls(k1=data["k1"], b=data["b"])
        index.ids = data["ids"]
        index.lengths = data["lengths"]
        index.postings = data["postings"]
        index._finish()
        return index
