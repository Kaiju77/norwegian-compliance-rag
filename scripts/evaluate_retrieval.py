"""Score a retriever on both test sets and print the tables.

Usage: python scripts/evaluate_retrieval.py --method bm25 [--split dev|test|all]
Writes data/results/<method>.json.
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


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--method", default="bm25", choices=["bm25"])
    p.add_argument("--split", default="all", choices=["dev", "test", "all"])
    args = p.parse_args()
    splits = ["dev", "test"] if args.split == "all" else [args.split]

    law_index = BM25Index.load(ROOT / "data" / "bm25_law.json.gz")
    questions = ts.load_questions(ROOT / "testsets" / "questions.jsonl")
    runs, not_covered = ev.law_runs(law_index.search, questions)

    result = {"method": args.method, "law": {}, "handbooks": {}, "not_covered": not_covered}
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
        index = BM25Index((pid, f"{heading} {text}") for pid, heading, text in split_passages(md))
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
    with open(out / f"{args.method}.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
