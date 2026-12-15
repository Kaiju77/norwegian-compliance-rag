"""Validate requirements/<framework>.json (hms, personvern) against data/chunks.jsonl.

Also checks that applies() gives not_applicable exactly where the answer
sheets of that framework say so. Exits with status 1 if any error is found.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag import requirements as rq  # noqa: E402
from rag import testsets as ts  # noqa: E402


def main():
    with open(ROOT / "data" / "chunks.jsonl", encoding="utf-8") as f:
        chunks = {c["id"]: c for c in map(json.loads, (l for l in f if l.strip()))}
    errors = []
    for framework, keys in ts.FRAMEWORK_KEYS.items():
        reqs = rq.load_requirements(ROOT / "requirements" / f"{framework}.json")
        errors += [f"{framework}: {e}" for e in rq.validate_requirements(reqs, chunks, keys)]
        print(f"{framework} requirements: {len(reqs)}")
        conditional = sum(1 for r in reqs if r.get("applies_when"))
        print(f"  with applies_when: {conditional}")

        by_key = {(r.get("chunk_id"), r.get("point")): r for r in reqs}
        for sheet_path in sorted((ROOT / "testsets" / "handbooks").glob("*.answers.json")):
            hid = sheet_path.name.split(".")[0]
            sheet = ts.load_answer_sheet(sheet_path)
            if "sources" in sheet or ts.sheet_framework(sheet) != framework:
                continue
            wrong = 0
            for entry in sheet["requirements"]:
                req = by_key.get((entry["chunk_id"], entry["point"]))
                if req is None:
                    continue  # reported by validate_requirements / check_testsets
                expected = entry["status"] != "not_applicable"
                if rq.applies(req, sheet) != expected:
                    wrong += 1
                    errors.append(
                        f"handbook {hid}: applies() disagrees with the sheet for "
                        f"{entry['chunk_id']} {entry['point']} (sheet: {entry['status']})"
                    )
            n_na = sum(1 for e in sheet["requirements"] if e["status"] == "not_applicable")
            print(f"  handbook {hid}: not_applicable on sheet {n_na}, applicability mismatches {wrong}")

    print(f"errors: {len(errors)}")
    for e in errors:
        print("  " + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
