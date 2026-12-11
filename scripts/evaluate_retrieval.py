"""Score a retriever on both test sets and print the tables.

Usage: python scripts/evaluate_retrieval.py --method METHOD [--split dev|test|all]
METHOD: bm25, nb-sbert, bge-m3, hybrid-nb-sbert, hybrid-bge-m3.
Hybrid is reciprocal rank fusion (k=60) of BM25 and the embedding method;
--weight W gives the embedding side weight W (BM25 weight 1), and --tune
prints dev scores for several weights (dev only; nothing is written).
Embedding methods need `scripts/build_embeddings.py --model ...` first.
Writes data/results/<method>.json (name gets _w<W> when --weight is used).
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag import evaluate as ev  # noqa: E402
from rag import requirements as rq  # noqa: E402
from rag import testsets as ts  # noqa: E402
from rag.bm25 import BM25Index  # noqa: E402
from rag.embed import EmbeddingIndex, Hybrid, SbertEncoder  # noqa: E402
from rag.handbooks import split_passages  # noqa: E402

COLS = ("n", "hit@1", "hit@5", "hit@10", "mrr@10")


def row(label, s):
    return f"| {label} | {s['n']} | {s['hit@1']:.3f} | {s['hit@5']:.3f} | {s['hit@10']:.3f} | {s['mrr@10']:.3f} |"


def print_table(title, rows):
    print(f"\n{title}\n")
    print("| group | n | hit@1 | hit@5 | hit@10 | MRR@10 |")
    print("|---|---|---|---|---|---|")
    for label, s in rows:
        print(row(label, s))


METHODS = ["bm25", "nb-sbert", "bge-m3", "hybrid-nb-sbert", "hybrid-bge-m3"]
TUNE_WEIGHTS = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]


def emb_name(method):
    return method[len("hybrid-"):] if method.startswith("hybrid-") else method


def make_retrievers(method, weight, encoder):
    """Return (law_search, passage_factory). passage_factory(items) -> object with search()."""
    bm25 = BM25Index.load(ROOT / "data" / "bm25_law.json.gz")
    if method == "bm25":
        return bm25, lambda items: BM25Index(items)
    name = emb_name(method)
    emb = EmbeddingIndex.load(ROOT / "data" / f"emb_{name.replace('-', '_')}", encoder)
    if method == name:
        return emb, lambda items: EmbeddingIndex.from_items(encoder, items)
    ws = [1.0, weight]
    return (Hybrid([bm25, emb], ws),
            lambda items: Hybrid([BM25Index(items), EmbeddingIndex.from_items(encoder, items)], ws))


def tune(args, questions, encoder):
    """Dev-only weight scan for a hybrid method."""
    if not args.method.startswith("hybrid-"):
        raise SystemExit("--tune is for the hybrid methods")
    dev = [q for q in questions if q["split"] == "dev"]
    print("| weight (embedding) | n | hit@1 | hit@5 | hit@10 | MRR@10 |\n|---|---|---|---|---|---|")
    bm25 = BM25Index.load(ROOT / "data" / "bm25_law.json.gz")
    name = emb_name(args.method)
    emb = EmbeddingIndex.load(ROOT / "data" / f"emb_{name.replace('-', '_')}", encoder)
    for w in TUNE_WEIGHTS:
        runs, _ = ev.law_runs(Hybrid([bm25, emb], [1.0, w]).search, dev)
        print(row(f"{w:g}", ev.summarize(runs)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--method", default="bm25", choices=METHODS)
    p.add_argument("--weight", type=float, default=None, help="hybrid: weight of the embedding side")
    p.add_argument("--tune", action="store_true", help="hybrid: print dev scores per weight and stop")
    p.add_argument("--split", default="all", choices=["dev", "test", "all"])
    args = p.parse_args()
    splits = ["dev", "test"] if args.split == "all" else [args.split]

    questions = ts.load_questions(ROOT / "testsets" / "questions.jsonl")
    encoder = SbertEncoder(emb_name(args.method)) if args.method != "bm25" else None
    if args.tune:
        tune(args, questions, encoder)
        return
    law_index, passages = make_retrievers(args.method, args.weight if args.weight is not None else 1.0, encoder)
    label_method = args.method + (f"_w{args.weight:g}" if args.weight is not None else "")
    runs, not_covered = ev.law_runs(law_index.search, questions)

    result = {"method": label_method, "law": {}, "handbooks": {}, "not_covered": not_covered}
    rows = []
    for split in splits:
        in_split = [r for r in runs if r["question"]["split"] == split]
        groups = [(f"{split} all", in_split)] + [
            (f"{split} {lang}", [r for r in in_split if r["question"]["language"] == lang])
            for lang in ts.LANGUAGES]
        for label, g in groups:
            if g:
                s = ev.summarize(g)
                result["law"][label] = s
                rows.append((label, s))
    print_table("Law questions (hit = chunk id without #n in relevant_ids)", rows)

    for split in splits:
        tops = [n["top_score"] for n in not_covered if n["split"] == split]
        if tops:
            print(f"\nnot_covered {split}: n={len(tops)}, top score min {min(tops):.2f} / "
                  f"mean {sum(tops) / len(tops):.2f} / max {max(tops):.2f}")
    answerable = [r for r in runs if r["question"]["split"] in splits]
    ans_tops = [law_index.search(r["question"]["question"], 1)[0][1] for r in answerable]
    if ans_tops:
        print(f"answerable {','.join(splits)}: top score min {min(ans_tops):.2f} / "
              f"mean {sum(ans_tops) / len(ans_tops):.2f} / max {max(ans_tops):.2f}")

    reqs = rq.load_requirements(ROOT / "requirements" / "hms.json")
    hb_rows, all_runs = [], []
    for sheet_path in sorted((ROOT / "testsets" / "handbooks").glob("*.answers.json")):
        hid = sheet_path.name.split(".")[0]
        sheet = ts.load_answer_sheet(sheet_path)
        md = (ROOT / "testsets" / "handbooks" / f"{hid}.md").read_text(encoding="utf-8")
        index = passages([(pid, f"{heading} {text}") for pid, heading, text in split_passages(md)])
        hruns = ev.handbook_runs(index.search, reqs, sheet)
        all_runs += hruns
        s = ev.summarize(hruns)
        result["handbooks"][hid] = s
        hb_rows.append((f"handbook {hid}", s))
    s = ev.summarize(all_runs)
    result["handbooks"]["all"] = s
    hb_rows.append(("all handbooks", s))
    print_table("Requirements to handbook passages", hb_rows)

    out = ROOT / "data" / "results"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{label_method}.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
