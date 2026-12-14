"""Ask one law question and print the answer with its citations.

Usage: python scripts/ask.py "spørsmål" [--model qwen3.5:9b]
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag.answer import answer_question  # noqa: E402
from rag.embed import EmbeddingIndex, SbertEncoder  # noqa: E402
from rag.llm import OllamaChat  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("question")
    p.add_argument("--model", default="qwen3.5:9b")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--no-rewrite", action="store_true", help="do not rewrite nn/en questions for search")
    p.add_argument("--no-core", action="store_true", help="do not keep places for the core laws")
    args = p.parse_args()
    chunks = {}
    with open(ROOT / "data" / "chunks.jsonl", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            chunks[c["id"]] = c
    searcher = EmbeddingIndex.load(ROOT / "data" / "emb_bge_m3", SbertEncoder("bge-m3"))
    res = answer_question(args.question, searcher, chunks, OllamaChat(args.model).complete_json, k=args.k,
                          rewrite=not args.no_rewrite, core=not args.no_core)
    if res["status"] == "error":
        raise SystemExit(f"The model gave no usable answer: {res['error']}")
    print(res["answer"])
    if res["not_covered"]:
        print("\n(The sources do not cover this question.)")
    for c in res["citations"]:
        print(f"- {c['citation']}  {c['url']}  [{c['id']}]")
    if res.get("check", {}).get("changed"):
        print(f"\n(Ledd check struck part of the answer: {res['check']['problem']})")


if __name__ == "__main__":
    main()
