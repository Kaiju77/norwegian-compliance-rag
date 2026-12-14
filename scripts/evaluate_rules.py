"""Score rule extraction and D status agreement for one fixed stand-in."""

import argparse
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.embed import SbertEncoder
from rag.gapcheck import check_handbook, handbook_searcher
from rag.handbooks import split_any
from rag.llm import OllamaChat
from rag.requirements import load_requirements
from rag.rules import extract_requirements, split_clauses
from rag.testsets import load_answer_sheet


def spans(text, row):
    if row.get("unquoted"):
        return []
    return [m.span() for quote in row["law_text"] if quote.strip()
            for m in re.finditer(re.escape(quote), text)]


def match_requirements(clauses, hand, extracted):
    """Map hand ids to extracted ids by one-to-one overlap in the actual source."""
    texts = {cid: text for cid, _, _, text in clauses}
    candidates = {}
    for gold in hand:
        text = texts[gold["chunk_id"]]
        target = spans(text, gold)
        choices = []
        for row in extracted:
            if row["chunk_id"] != gold["chunk_id"]:
                continue
            # Prefer longer shared spans. Separator whitespace alone isn't a match.
            overlap = max((len(text[max(a, c):min(b, d)].strip())
                           for a, b in target for c, d in spans(text, row)), default=0)
            if overlap:
                choices.append((overlap, row["id"]))
        candidates[gold["id"]] = [rid for _, rid in sorted(choices, key=lambda x: -x[0])]

    # A broad quote can cover two duties. Reassign it if a narrower alternative
    # leaves room for another match, without counting any extraction twice.
    owners = {}

    def assign(gid, seen):
        for rid in candidates[gid]:
            if rid in seen:
                continue
            seen.add(rid)
            if rid not in owners or assign(owners[rid], seen):
                owners[rid] = gid
                return True
        return False

    for gid in sorted(candidates, key=lambda key: len(candidates[key])):
        assign(gid, set())
    return {gid: rid for rid, gid in owners.items()}


def evaluate(doc, text, hand, markdown, sheet, searcher, complete_json, k=8):
    clauses = split_clauses(text, doc)
    title = hand[0]["citation"].removesuffix(" " + hand[0]["point"])
    extracted = extract_requirements(clauses, title, complete_json)
    matches = match_requirements(clauses, hand, extracted)
    n = len(extracted)
    result = {
        "doc": doc, "hand_count": len(hand), "extracted_count": n, "matched": len(matches),
        "recall": len(matches) / len(hand), "precision": len(matches) / n if n else 0,
        "unquoted_share": sum(r["unquoted"] for r in extracted) / n if n else 0,
    }
    expected = {r["id"]: r["status"] for r in sheet["requirements"]}
    applicable = [r["id"] for r in hand if expected[r["id"]] != "not_applicable"]
    company = {"employees": sheet["employees"], "special_danger": sheet.get("special_danger", True)}

    def agreement(rows, mapping):
        report = check_handbook(markdown, company, rows, searcher, complete_json, k=k)
        statuses = {f["req_id"]: f["status"] for f in report["findings"]}
        right = sum(statuses.get(mapping.get(gid)) == expected[gid] for gid in applicable)
        matched = sum(gid in mapping for gid in applicable)
        return {"correct": right, "total": len(applicable),
                "accuracy": right / len(applicable) if applicable else 0,
                "matched_accuracy": right / matched if matched else None,
                "errors": list(statuses.values()).count("error")}

    result["D_extracted"] = agreement(extracted, matches)
    result["D_hand"] = agreement(hand, {r["id"]: r["id"] for r in hand})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doc", required=True, choices=["iso-standin", "tariff-standin"])
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--k", type=int, default=8)
    args = parser.parse_args()
    rules = ROOT / "testsets" / "rules"
    books = ROOT / "testsets" / "handbooks"
    text = (rules / f"{args.doc}.md").read_text(encoding="utf-8")
    hand = load_requirements(rules / f"{args.doc}.requirements.json")
    markdown = (books / "D.md").read_text(encoding="utf-8")
    sheet = load_answer_sheet(books / "D.answers.json")
    os.environ["HF_HUB_OFFLINE"] = "1"
    searcher = handbook_searcher(SbertEncoder("bge-m3"), split_any(markdown))
    model = OllamaChat(args.model)
    result = evaluate(args.doc, text, hand, markdown, sheet, searcher, model.complete_json, args.k)
    print(json.dumps({**result, "model": args.model, "k": args.k, "calls": model.calls}, indent=2))


if __name__ == "__main__":
    main()
