"""Export the local examples and prepared answers for a static web server."""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.answer import answer_question
from rag.demo import build_demo
from rag.gapcheck import check_handbook
from rag.testsets import load_questions
from scripts.serve import load_app


def export(app, questions, out, commit):
    def check(markdown, company, passages, framework):
        reqs = [r for r in app.reqs if r.get("framework", "hms") == framework]
        return check_handbook(markdown, company, reqs, app.make_searcher(passages), app.complete_json)

    def answer(text):
        return answer_question(text, app.law_searcher, app.chunks, app.complete_json)

    demo = build_demo(app.examples, app.reqs, questions, app.chunks, check, answer,
                      model=app.model, date=date.today().isoformat(), commit=commit)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "app.js", "style.css"):
        shutil.copyfile(ROOT / "web" / name, out / name)
    (out / "demo.json").write_text(json.dumps(demo, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "site")
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--questions-limit", type=int, help="Export only the first N questions")
    args = parser.parse_args()
    if args.questions_limit is not None and args.questions_limit < 0:
        parser.error("--questions-limit must be non-negative")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    questions = load_questions(ROOT / "testsets/questions.jsonl")
    questions.extend(load_questions(ROOT / "testsets/questions-personvern.jsonl"))
    questions = questions[:args.questions_limit]
    export(load_app(args.model), questions, args.out, commit)
    print(f"Wrote {args.out} with {len(questions)} questions.")


if __name__ == "__main__":
    main()
