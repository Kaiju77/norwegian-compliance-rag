"""Read the downloaded archives and write data/chunks.jsonl, then print a summary."""

import json
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from rag.ingest import iter_archive_documents, parse_document  # noqa: E402

ARCHIVES = ["gjeldende-lover.tar.bz2", "gjeldende-sentrale-forskrifter.tar.bz2"]


def main() -> int:
    raw = os.path.join(ROOT, "data", "raw")
    out_path = os.path.join(ROOT, "data", "chunks.jsonl")
    docs = skipped = errors = total = 0
    langs: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    ids: set[str] = set()
    doc_ids: set[str] = set()
    dupes = 0
    with open(out_path, "w", encoding="utf-8", newline="\n") as out:
        for name in ARCHIVES:
            path = os.path.join(raw, name)
            if not os.path.exists(path):
                print(f"missing {path}; run scripts/download_lovdata.py first")
                return 1
            for member, data in iter_archive_documents(path):
                try:
                    chunks, skip = parse_document(data)
                except ET.ParseError as e:
                    errors += 1
                    print(f"parse error in {member}: {e}")
                    continue
                if chunks and chunks[0].doc_id in doc_ids:
                    # Same document id in two files (Grunnloven in nb and nn): tag the later one.
                    chunks, skip = parse_document(data, id_tag=chunks[0].language)
                if chunks:
                    doc_ids.add(chunks[0].doc_id)
                docs += 1
                skipped += skip
                for c in chunks:
                    if c.id in ids:
                        dupes += 1
                    ids.add(c.id)
                    langs[c.language] += 1
                    kinds[c.kind] += 1
                    out.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
                    total += 1
    print(f"documents: {docs} (parse errors: {errors})")
    print(f"chunks: {total} -> {out_path}")
    print(f"skipped (repealed or empty): {skipped}")
    print(f"by kind: {dict(kinds)}")
    print(f"by language: {dict(langs)}")
    print(f"duplicate ids: {dupes}")
    return 0 if dupes == 0 and errors == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
