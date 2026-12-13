import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rag.demo import build_demo
from rag.web import App
from scripts import export_demo
from tests.test_web import CHUNK, CID, REQ, SHEET, Search

QUESTION = {"id": "q1", "language": "nb", "split": "dev", "question": "Hva er kravet?",
            "kind": "lookup", "answer": "Referanse", "relevant_ids": [CID]}


def fixture_app():
    def complete(system, user):
        return {"status": "covered", "reason": "<test>", "passages": ["B-1", "unknown"],
                "answer": "Et svar", "claims": [{"source": CID, "ledd": None, "quote": "x"}]}

    return App({CID: CHUNK, "unused": {}}, [REQ], {"B": ("# B-1 HMS\nLes dette.", dict(SHEET, sector="mat"))},
               Search([CID]), lambda passages: Search(["B-1"]), complete, model="fixture")


class DemoTests(unittest.TestCase):
    def snapshot(self, questions, result):
        part = CID + "#2"
        return build_demo({}, [], questions, {part: dict(CHUNK, id=part, part=2)}, None,
                          lambda text: result, model="model", date="2026-12-13", commit="abc")

    def test_citation_parts_misses_and_abstentions(self):
        questions = [QUESTION, dict(QUESTION, relevant_ids=["other"]),
                     dict(QUESTION, kind="not_covered", relevant_ids=[])]
        result = {"status": "ok", "answer": "Svar", "sources": [CID + "#2"], "not_covered": False}
        demo = self.snapshot(questions, result)
        self.assertEqual([q["hit"] for q in demo["questions"]], [True, False, None])
        self.assertEqual(list(demo["chunks"]), [CID + "#2"])
        self.assertIn("del 2", demo["chunks"][CID + "#2"]["citation"])
        abstained = self.snapshot(questions, dict(result, sources=[], not_covered=True))
        self.assertEqual([q["hit"] for q in abstained["questions"]], [False, False, None])
        self.assertFalse(abstained["chunks"])

    def test_failed_answer_stops_export(self):
        with self.assertRaisesRegex(ValueError, "q1"):
            self.snapshot([QUESTION], {"status": "error"})

    def test_export_files_and_shared_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            export_demo.export(fixture_app(), [QUESTION], out, "abc")
            self.assertEqual({p.name for p in out.iterdir()}, {"index.html", "app.js", "style.css", "demo.json"})
            for name in ("index.html", "app.js", "style.css"):
                self.assertEqual((out / name).read_bytes(), (export_demo.ROOT / "web" / name).read_bytes())
            data = json.loads((out / "demo.json").read_text(encoding="utf-8"))
        self.assertEqual((data["commit"], data["model"]), ("abc", "fixture"))
        self.assertRegex(data["date"], r"^\d{4}-\d{2}-\d{2}$")
        book, = data["examples"]
        self.assertEqual(book["sector"], "mat")
        self.assertEqual((book["id"], book["name"], book["employees"], book["special_danger"]),
                         ("B", "Kafé", 12, False))
        finding, = book["findings"]
        self.assertEqual((finding["status"], finding["expected"], finding["reason"]), ("covered", "missing", "<test>"))
        self.assertEqual(finding["dropped"], ["unknown"])
        self.assertEqual(finding["flags"], [])
        self.assertEqual(finding["passages"], [{"id": "B-1", "heading": "B-1 HMS", "text": "Les dette."}])
        self.assertEqual(book["scores"]["gap_recall"], 0)
        self.assertEqual(data["chunks"], {CID: {"id": CID, "citation": "Lov § 1",
                                               "url": CHUNK["url"], "text": CHUNK["text"]}})
        self.assertEqual(data["questions"], [{
            "id": "q1", "question": QUESTION["question"], "split": "dev", "language": "nb",
            "answer": "Et svar", "reference": "Referanse", "citations": [CID],
            "hit": True, "not_covered": False, "labels": {CID: "Lov § 1"},
        }])

    def test_static_assets_resolve_beside_snapshot_and_local_server_has_no_snapshot(self):
        web = export_demo.ROOT / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="./app.js"', html)
        self.assertIn('href="./style.css"', html)
        self.assertIn('fetch("./demo.json")', (web / "app.js").read_text(encoding="utf-8"))
        app = fixture_app()
        self.assertEqual(app.route("GET", "/demo.json")[0], 404)
        self.assertEqual(app.route("GET", "/api/examples")[0], 200)

    def test_quick_run_keeps_handbooks(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(sys, "argv", ["export", "--out", tmp, "--model", "fixture", "--questions-limit", "0"]),
            patch.object(export_demo, "load_app", return_value=fixture_app()) as load,
            patch.object(export_demo, "load_questions", return_value=[QUESTION]),
            patch.object(export_demo.subprocess, "check_output", return_value="abc\n"),
            patch("builtins.print"),
        ):
            export_demo.main()
            load.assert_called_once_with("fixture")
            data = json.loads((Path(tmp) / "demo.json").read_text(encoding="utf-8"))
            self.assertEqual(data["questions"], [])
            self.assertEqual(list(data["chunks"]), [CID])
