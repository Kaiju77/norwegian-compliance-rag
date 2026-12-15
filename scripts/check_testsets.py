"""Validate everything in testsets/ against data/chunks.jsonl and print counts.

Exits with status 1 if any error is found.
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag import testsets as ts  # noqa: E402


def main():
    chunks_path = ROOT / "data" / "chunks.jsonl"
    with open(chunks_path, encoding="utf-8") as f:
        chunk_ids = {json.loads(line)["id"] for line in f if line.strip()}
    print(f"chunks: {len(chunk_ids)}")

    errors = []
    base = ROOT / "testsets"

    seen_ids = set()
    for name in ("questions.jsonl", "questions-personvern.jsonl"):
        questions = ts.load_questions(base / name)
        errors += [f"{name}: {e}" for e in ts.validate_questions(questions, chunk_ids)]
        clash = seen_ids & {q.get("id") for q in questions}
        errors += [f"{name}: question id {qid} is also used in another file" for qid in sorted(clash)]
        seen_ids |= {q.get("id") for q in questions}
        print(f"{name}: {len(questions)}")
        for field in ("language", "kind", "split"):
            counts = Counter(q.get(field) for q in questions)
            print(f"  by {field}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items(), key=str)))
    rule_lists = {}
    for rule_path in sorted((base / "rules").glob("*.md")):
        doc = rule_path.stem
        reqs = ts.load_answer_sheet(rule_path.with_name(f"{doc}.requirements.json"))
        rule_lists[doc] = reqs
        errors += ts.validate_rule_list(doc, rule_path.read_text(encoding="utf-8"), reqs)
        print(f"rules {doc}: {len(reqs)} requirements")

    for sheet_path in sorted((base / "handbooks").glob("*.answers.json")):
        hid = sheet_path.name.split(".")[0]
        md_path = sheet_path.with_name(f"{hid}.md")
        if not md_path.exists():
            errors.append(f"{hid}: handbook file {md_path.name} not found")
            continue
        text = md_path.read_text(encoding="utf-8")
        sheet = ts.load_answer_sheet(sheet_path)
        passages = ts.handbook_passage_ids(text)
        errors += [f"{hid}: {e}" for e in ts.validate_handbook(text)]
        if "sources" in sheet:
            errors += [f"{hid}: {e}" for e in ts.validate_rule_sheet(sheet, passages, rule_lists)]
        else:
            errors += [f"{hid}: {e}" for e in ts.validate_answer_sheet(sheet, passages, chunk_ids)]
        statuses = Counter(r.get("status") for r in sheet.get("requirements", []))
        print(
            f"handbook {hid}: {len(text.split())} words, {len(passages)} passages, "
            f"{len(sheet.get('requirements', []))} requirements: "
            + ", ".join(f"{k}={v}" for k, v in sorted(statuses.items(), key=str))
        )

    print(f"errors: {len(errors)}")
    for e in errors:
        print("  " + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
