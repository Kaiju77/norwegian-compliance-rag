"""Score answers to law questions (bge-m3 search + a local model).

Usage: python scripts/evaluate_answers.py --split dev|test [--model qwen3.5:9b] [--k 8] [--limit N] [--judge]
       python scripts/evaluate_answers.py --judge-only data/results/<file>.json [--model qwen3.5:9b]
       python scripts/evaluate_answers.py --check-only data/results/<file>.json --tag <tag>
Use dev while building; test is run once at the end. Writes
data/results/answers_<model>_<split>[_<tag>].json. --judge also asks the model whether each
answer agrees with the reference (a rough score for comparing runs); --judge-only does that
for an earlier results file and writes the verdicts into it. --check-only runs the ledd check
(PLAN item 9) on the stored answers of an earlier run, judges them and writes a new file with the tag.
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag import evaluate as ev  # noqa: E402
from rag import testsets as ts  # noqa: E402
from rag.answer import answer_question, check_answer  # noqa: E402
from rag.judge import judge_results  # noqa: E402
from rag.language import detect_language  # noqa: E402
from rag.embed import EmbeddingIndex, SbertEncoder  # noqa: E402
from rag.llm import OllamaChat  # noqa: E402


def load_chunks(path):
    chunks = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                c = json.loads(line)
                chunks[c["id"]] = c
    return chunks


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--questions", type=Path, default=ROOT / "testsets" / "questions.jsonl")
    p.add_argument("--split", choices=["dev", "test"])
    p.add_argument("--judge", action="store_true", help="also judge answers against the reference")
    p.add_argument("--judge-only", type=Path, help="judge an earlier results file and write the verdicts into it")
    p.add_argument("--check-only", type=Path, help="run the ledd check on an earlier results file")
    p.add_argument("--no-check", action="store_true", help="do not run the ledd check after each answer")
    p.add_argument("--tag", default="", help="added to the output file name")
    p.add_argument("--model", default="qwen3.5:9b")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--no-rewrite", action="store_true", help="do not rewrite nn/en questions for search")
    p.add_argument("--no-core", action="store_true", help="do not keep places for the core laws")
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args()
    all_questions = ts.load_questions(args.questions)
    if args.judge_only:
        judge_only(args.judge_only, all_questions, OllamaChat(args.model))
        return
    if args.check_only:
        if not args.tag:
            p.error("--check-only needs --tag for the new file")
        check_only(args.check_only, args.tag, all_questions, OllamaChat(args.model))
        return
    if not args.split:
        p.error("--split is needed unless --judge-only is given")

    questions = [q for q in all_questions if q["split"] == args.split]
    if args.limit:
        questions = questions[:args.limit]
    chunks = load_chunks(ROOT / "data" / "chunks.jsonl")
    encoder = SbertEncoder("bge-m3")
    searcher = EmbeddingIndex.load(ROOT / "data" / "emb_bge_m3", encoder)
    llm = OllamaChat(args.model)

    t0 = time.time()
    results = []
    for i, q in enumerate(questions, start=1):
        res = answer_question(q["question"], searcher, chunks, llm.complete_json, k=args.k,
                              rewrite=not args.no_rewrite, core=not args.no_core, check=not args.no_check)
        res["id"] = q["id"]
        results.append(res)
        flag = "NOT_COVERED" if res["not_covered"] else ",".join(res["sources"])
        print(f"{i:3} {q['id']} {q['kind']:11} {q['language']} -> {flag} {res.get('error', '')}", flush=True)

    def language_match(rs, qs):
        ok = [r for r in rs if r["status"] == "ok"]
        if not ok:
            return 0.0
        by_id = {q["id"]: q["language"] for q in qs}
        return sum(detect_language(r["answer"]) == by_id[r["id"]] for r in ok) / len(ok)

    scores = {"all": ev.answer_scores(results, questions)}
    scores["all"]["language_match"] = language_match(results, questions)
    for lang in ts.LANGUAGES:
        idx = [i for i, q in enumerate(questions) if q["language"] == lang]
        if idx:
            scores[lang] = ev.answer_scores([results[i] for i in idx], [questions[i] for i in idx])
            scores[lang]["language_match"] = language_match([results[i] for i in idx], [questions[i] for i in idx])
    if args.judge:
        scores["judge"] = judge_results(results, questions, llm.complete_json)
        print_judge(scores["judge"])
    print(f"\nSplit {args.split}, model {args.model}, {time.time() - t0:.0f} s")
    print("| group | n | answerable | not_covered precision | not_covered recall | citation hit | citation precision | language match | errors |")
    print("|---|---|---|---|---|---|---|---|---|")
    for label, s in scores.items():
        if label not in ("all",) + tuple(ts.LANGUAGES):
            continue
        print(f"| {label} | {s['n']} | {s['answerable']} | {s['not_covered_precision']:.3f} | "
              f"{s['not_covered_recall']:.3f} | {s['citation_hit']:.3f} | {s['citation_precision']:.3f} | {s['language_match']:.3f} | {s['errors']} |")
    out = ROOT / "data" / "results"
    out.mkdir(parents=True, exist_ok=True)
    safe = args.model.replace(":", "-").replace("/", "-")
    tag = f"_{args.tag}" if args.tag else ""
    with open(out / f"answers_{safe}_{args.split}{tag}.json", "w", encoding="utf-8") as f:
        json.dump({"model": args.model, "split": args.split, "k": args.k, "rewrite": not args.no_rewrite, "core": not args.no_core, "check": not args.no_check, "scores": scores,
                   "seconds": round(time.time() - t0, 1), "tokens": [llm.prompt_tokens, llm.output_tokens],
                   "results": results}, f, ensure_ascii=False, indent=1)


def print_judge(s):
    print(f"judge: {s['judged']} judged, agrees {s['agrees']:.3f}, partial {s['partial']:.3f}, "
          f"contradicts {s['contradicts']:.3f}, errors {s['errors']}")


def judge_only(path, questions, llm):
    with open(path, encoding="utf-8") as f:
        run = json.load(f)
    run["scores"]["judge"] = judge_results(run["results"], questions, llm.complete_json)
    print_judge(run["scores"]["judge"])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(run, f, ensure_ascii=False, indent=1)


def check_only(path, tag, questions, llm):
    with open(path, encoding="utf-8") as f:
        run = json.load(f)
    chunks = load_chunks(ROOT / "data" / "chunks.jsonl")
    changed = 0
    for r in run["results"]:
        if r["status"] != "ok" or not r["sources"]:
            continue
        ids = r["sources"] + [c["id"] for c in r.get("see_also", [])]
        r["answer_before_check"] = r["answer"]
        r["answer"], r["check"] = check_answer(r["question"], r["answer"], [chunks[i] for i in ids],
                                               r["language"], llm.complete_json)
        changed += r["check"]["changed"]
        if r["check"]["changed"]:
            print(f"{r['id']} changed: {r['check']['problem']}", flush=True)
    print(f"{changed} answers changed")
    run["check"] = True
    run["scores"]["judge"] = judge_results(run["results"], questions, llm.complete_json)
    print_judge(run["scores"]["judge"])
    out = path.with_name(f"{path.stem}_{tag}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(run, f, ensure_ascii=False, indent=1)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
