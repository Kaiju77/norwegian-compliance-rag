"""Gap check: judge a handbook against its framework's requirements with a local model.

Usage: python scripts/gap_check.py --handbook A|B|C|E|F|all [--model qwen3.5:9b] [--k 8]
       python scripts/gap_check.py --file HANDBOOK.pdf|.docx|.md|.txt --sheet SHEET.json [--tag NAME]
The --file form reads the handbook as the web page does (passages P1, P2, ... when it has
no ids); sheet entries may give "quotes" instead of passage ids.
Needs Ollama running and the bge-m3 encoder (CPU). Writes
data/results/gap_<model>_<handbook>.json and prints one line per requirement,
then the scores when an answer sheet exists. Tune prompts on A and B only.
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag.requirements import framework_requirements, sheet_company  # noqa: E402
from rag import evaluate as ev  # noqa: E402
from rag import testsets as ts  # noqa: E402
from rag.embed import SbertEncoder  # noqa: E402
from rag.gapcheck import check_handbook, handbook_searcher  # noqa: E402
from rag.docx import read_docx  # noqa: E402
from rag.handbooks import quote_passages, split_any, split_passages  # noqa: E402
from rag.pdf import pdf_to_text  # noqa: E402
from rag.llm import OllamaChat  # noqa: E402


def print_report(report):
    for f in report["findings"]:
        ids = ",".join(p["id"] for p in f["passages"])
        extra = f"  [{'; '.join(f['flags'])}]" if f["flags"] else ""
        extra += f"  (dropped {f['dropped']})" if f["dropped"] else ""
        print(f"{f['req_id']:7} {f['status']:15} {f['citation'][:48]:48} {ids:14} {f['reason']}{extra}")


def print_scores(hid, s):
    print(f"\nHandbook {hid}: n={s['n']} accuracy {s['accuracy']:.3f}, gap recall {s['gap_recall']:.3f}, "
          f"gap precision {s['gap_precision']:.3f} (gold gaps {s['gaps_gold']}, predicted {s['gaps_predicted']}), "
          f"passage precision {s['passage_precision']:.3f}, recall {s['passage_recall']:.3f}, errors {s['errors']}")
    print("gold \\ predicted: " + " ".join(f"{p:>8}" for p in ev.GAP_LABELS))
    for g, row in s["confusion"].items():
        print(f"{g:>17}: " + " ".join(f"{row[p]:>8}" for p in ev.GAP_LABELS))


def read_handbook(path):
    path = Path(path)
    data = path.read_bytes()
    if path.suffix.lower() == ".pdf":
        return pdf_to_text(data)
    if path.suffix.lower() == ".docx":
        return read_docx(data)
    return data.decode("utf-8-sig")


def resolve_quotes(sheet, passages):
    """Fill each entry's passage ids from its quotes (entries without quotes are kept)."""
    for r in sheet["requirements"]:
        if r.get("quotes"):
            r["passages"] = quote_passages(passages, r["quotes"])
    return sheet


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--handbook", default="all", choices=[*ts.EXAMPLES, "all"])
    p.add_argument("--model", default="qwen3.5:9b")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--file", help="a handbook outside testsets/ (needs --sheet)")
    p.add_argument("--sheet", help="answer sheet with company facts for --file")
    p.add_argument("--tag", default="file", help="name for the --file result")
    args = p.parse_args()
    if bool(args.file) != bool(args.sheet):
        p.error("--file and --sheet go together")
    hids = [args.tag] if args.file else ts.EXAMPLES if args.handbook == "all" else [args.handbook]

    encoder = SbertEncoder("bge-m3")
    llm = OllamaChat(args.model)
    out = ROOT / "data" / "results"
    out.mkdir(parents=True, exist_ok=True)
    safe = args.model.replace(":", "-").replace("/", "-")
    for hid in hids:
        t0 = time.time()
        if args.file:
            sheet = ts.load_answer_sheet(args.sheet)
            md = read_handbook(args.file)
            passages = split_any(md)
            resolve_quotes(sheet, passages)
        else:
            sheet = ts.load_answer_sheet(ROOT / "testsets" / "handbooks" / f"{hid}.answers.json")
            md = (ROOT / "testsets" / "handbooks" / f"{hid}.md").read_text(encoding="utf-8")
            passages = split_passages(md)
        searcher = handbook_searcher(encoder, passages)
        company = sheet_company(sheet)
        reqs = framework_requirements(ROOT, ts.sheet_framework(sheet))
        report = check_handbook(md, company, reqs, searcher, llm.complete_json, k=args.k)
        scores = ev.gap_scores(report, sheet)
        report.update({"handbook": hid, "model": args.model, "k": args.k, "scores": scores,
                       "seconds": round(time.time() - t0, 1), "tokens": [llm.prompt_tokens, llm.output_tokens]})
        print(f"\n== Handbook {hid} ({sheet['company']}), model {args.model}, {report['seconds']} s")
        print_report(report)
        print_scores(hid, scores)
        with open(out / f"gap_{safe}_{hid}.json", "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
