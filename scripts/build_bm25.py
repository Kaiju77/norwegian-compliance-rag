"""Build the BM25 index for the law chunks: data/bm25_law.json.gz."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag.bm25 import BM25Index  # noqa: E402
from rag.retrieval import chunk_text  # noqa: E402


def main():
    start = time.time()

    def docs():
        with open(ROOT / "data" / "chunks.jsonl", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    c = json.loads(line)
                    yield c["id"], chunk_text(c)

    index = BM25Index(docs())
    out = ROOT / "data" / "bm25_law.json.gz"
    index.save(out)
    print(f"indexed {len(index.ids)} chunks, {len(index.postings)} terms -> {out} "
          f"({time.time() - start:.0f}s)")


if __name__ == "__main__":
    main()
