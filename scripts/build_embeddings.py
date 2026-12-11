"""Embed every law chunk and store the vectors in data/. Resumable.

Usage: python scripts/build_embeddings.py --model {nb-sbert,bge-m3} [--limit N] [--out DIR]
Stop it any time (Ctrl+C); run the same command again and it continues.
Output: data/emb_<model>/ with batch_*.npy, ids.txt and meta.json.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag.embed import SbertEncoder, windows_for  # noqa: E402
from rag.retrieval import chunk_text  # noqa: E402

BATCH_CHUNKS = 500


def fmt(sec):
    sec = int(sec)
    return f"{sec // 3600}h{sec % 3600 // 60:02d}m"


def build(encoder, chunks, out, model, batch_chunks=BATCH_CHUNKS, log=print):
    out.mkdir(parents=True, exist_ok=True)
    meta_path = out / "meta.json"
    ids = [c["id"] for c in chunks]
    meta = {"model": model, "total_chunks": len(ids), "batch_chunks": batch_chunks,
            "window_tokens": encoder.window_tokens, "done_batches": 0, "done_chunks": 0}
    if meta_path.exists():
        old = json.loads(meta_path.read_text(encoding="utf-8"))
        same = all(old[k] == meta[k] for k in ("model", "batch_chunks", "window_tokens", "total_chunks"))
        if not same:
            raise SystemExit(f"{out} was built with other settings; delete it or use --out")
        meta = old
    (out / "ids.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")
    start_chunk = meta["done_chunks"]
    t0, n_windows = time.time(), 0
    for b in range(meta["done_batches"], (len(chunks) + batch_chunks - 1) // batch_chunks):
        batch = chunks[b * batch_chunks:(b + 1) * batch_chunks]
        texts, owners = [], []
        for n, c in enumerate(batch):
            for w in windows_for(encoder, chunk_text(c)):
                texts.append(w)
                owners.append(b * batch_chunks + n)
        vecs = encoder.encode(texts)
        np.save(out / f"batch_{b:05d}_vec.npy", vecs.astype(np.float16))
        np.save(out / f"batch_{b:05d}_own.npy", np.asarray(owners, dtype=np.int64))
        n_windows += len(texts)
        meta["done_batches"] = b + 1
        meta["done_chunks"] = b * batch_chunks + len(batch)
        meta_path.write_text(json.dumps(meta), encoding="utf-8")  # written last: a batch counts only when saved
        done = meta["done_chunks"] - start_chunk
        el = time.time() - t0
        eta = el / done * (len(chunks) - meta["done_chunks"])
        log(f"{meta['done_chunks']}/{len(chunks)} chunks, {n_windows} windows, "
            f"{done / el:.1f} chunks/s, elapsed {fmt(el)}, ETA {fmt(eta)}")
    return meta


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True, choices=["nb-sbert", "bge-m3"])
    p.add_argument("--limit", type=int, help="only the first N chunks (for timing)")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    out = args.out or ROOT / "data" / f"emb_{args.model.replace('-', '_')}"
    chunks = []
    with open(ROOT / "data" / "chunks.jsonl", encoding="utf-8") as f:
        for line in f:
            chunks.append(json.loads(line))
            if args.limit and len(chunks) >= args.limit:
                break
    encoder = SbertEncoder(args.model)
    build(encoder, chunks, out, args.model)
    print("done")


if __name__ == "__main__":
    main()
