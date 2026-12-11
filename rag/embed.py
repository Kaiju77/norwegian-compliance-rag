"""Embedding search. The only module that imports sentence_transformers (lazily).

An encoder is any object with:
  token_spans(text) -> list[(start, end)]   character span of each token
  encode(texts)     -> numpy array (n, dim) of L2-normalised vectors
  window_tokens     -> max content tokens per window
Tests inject a fake encoder, so no model is needed.
"""

import json
from pathlib import Path

import numpy as np

MODELS = {
    # name: (hugging face id, window size in content tokens)
    # nb-sbert-base is trained at 75 tokens; bge-m3 can take 8192 but we cap at 512 (decision 1).
    "nb-sbert": ("NbAiLab/nb-sbert-base", 73),
    "bge-m3": ("BAAI/bge-m3", 510),
}


def split_windows(text, spans, window, overlap):
    """Cut text into windows of at most `window` tokens, `overlap` tokens shared."""
    if len(spans) <= window:
        return [text]
    step = max(1, window - overlap)
    out, i = [], 0
    while True:
        j = min(i + window, len(spans))
        out.append(text[spans[i][0]:spans[j - 1][1]])
        if j == len(spans):
            return out
        i += step


def windows_for(encoder, text, overlap=None):
    window = encoder.window_tokens
    if overlap is None:
        overlap = window // 5
    spans = encoder.token_spans(text)
    return split_windows(text, spans, window, overlap)


class SbertEncoder:
    def __init__(self, name, device="cpu", batch_size=32):
        from sentence_transformers import SentenceTransformer  # lazy: heavy import
        hf_id, self.window_tokens = MODELS[name]
        self.name = name
        self.model = SentenceTransformer(hf_id, device=device)
        self.batch_size = batch_size
        # Sequence length: window plus the two special tokens.
        self.model.max_seq_length = self.window_tokens + 2
        self.tokenizer = self.model.tokenizer

    def token_spans(self, text):
        enc = self.tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
        return [tuple(o) for o in enc["offset_mapping"]]

    def encode(self, texts):
        vecs = self.model.encode(list(texts), batch_size=self.batch_size, normalize_embeddings=True,
                                 show_progress_bar=False, convert_to_numpy=True)
        return np.asarray(vecs, dtype=np.float32)


class EmbeddingIndex:
    """Windows of many items in one matrix; an item scores as its best window."""

    def __init__(self, ids, matrix, owners, encoder=None):
        self.ids = list(ids)
        self.matrix = np.asarray(matrix, dtype=np.float32)
        self.owners = np.asarray(owners, dtype=np.int64)  # item index of each row, non-decreasing
        self.encoder = encoder
        self._starts = np.flatnonzero(np.r_[True, np.diff(self.owners) != 0]) if len(self.owners) else np.array([], dtype=np.int64)
        self._starts_owner = self.owners[self._starts] if len(self.owners) else self._starts

    def search(self, query, k=10):
        q = self.encoder.encode([query])[0]
        return self.search_vector(q, k)

    def search_vector(self, q, k=10):
        sims = self.matrix @ q
        best = np.maximum.reduceat(sims, self._starts)
        k = min(k, len(best))
        top = np.argpartition(-best, k - 1)[:k]
        top = top[np.argsort(-best[top], kind="stable")]
        return [(self.ids[self._starts_owner[t]], float(best[t])) for t in top]

    @classmethod
    def from_items(cls, encoder, items, overlap=None):
        """items: iterable of (id, text). Used for small sets such as handbook passages."""
        ids, texts, owners = [], [], []
        for n, (item_id, text) in enumerate(items):
            ids.append(item_id)
            for w in windows_for(encoder, text, overlap):
                texts.append(w)
                owners.append(n)
        return cls(ids, encoder.encode(texts), owners, encoder)

    @classmethod
    def load(cls, directory, encoder=None):
        d = Path(directory)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        mats, owners = [], []
        for b in range(meta["done_batches"]):
            mats.append(np.load(d / f"batch_{b:05d}_vec.npy").astype(np.float32))
            owners.append(np.load(d / f"batch_{b:05d}_own.npy"))
        ids = [l.rstrip("\n") for l in (d / "ids.txt").read_text(encoding="utf-8").splitlines()]
        return cls(ids[:meta["done_chunks"]], np.concatenate(mats), np.concatenate(owners), encoder)


class Hybrid:
    """Reciprocal rank fusion of several retrievers: sum of weight/(rrf_k + rank)."""

    def __init__(self, searchers, weights=None, rrf_k=60, depth=100):
        self.searchers = list(searchers)
        self.weights = list(weights) if weights else [1.0] * len(self.searchers)
        self.rrf_k = rrf_k
        self.depth = depth

    def search(self, query, k=10):
        fused = {}
        for s, w in zip(self.searchers, self.weights):
            for rank, (i, _) in enumerate(s.search(query, self.depth), start=1):
                fused[i] = fused.get(i, 0.0) + w / (self.rrf_k + rank)
        return sorted(fused.items(), key=lambda x: -x[1])[:k]
