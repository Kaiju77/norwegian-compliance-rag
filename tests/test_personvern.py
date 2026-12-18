import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rag import gapcheck, testsets
from rag.answer import CORE_DOCS, core_first, prefer_core
from rag.requirements import applies
from scripts import evaluate_answers, export_demo, gap_check, serve
from tests.test_demo import QUESTION
from tests.test_web import CHUNK, CID, REQ, SHEET, Search

GDPR = "LOV-2018-06-15-38/gdpr/a15"
PV = dict(REQ, id="pv-01", chunk_id=GDPR, applies_when={"uses_cameras": True})


class FrameworkTests(unittest.TestCase):
    def test_sheet_default_and_keys(self):
        self.assertEqual(testsets.sheet_framework(SHEET), "hms")
        for name, keys in [("hms", testsets.REQUIRED_KEYS), ("personvern", testsets.PERSONVERN_KEYS)]:
            framework = testsets.FRAMEWORKS[name]
            self.assertEqual(framework.name, name)
            self.assertEqual(framework.keys, keys)
            self.assertEqual(framework.file, f"requirements/{name}.json")

    def test_roles_preserve_output_and_citations(self):
        complete = Mock(return_value={"status": "missing"})
        for req, role in [
            (REQ, "Du er en nøyaktig HMS-revisor. Du vurderer om utdrag fra en HMS-håndbok oppfyller ett lovkrav."),
            (dict(PV, framework="personvern"), "Du er en nøyaktig personvernrevisor. Du vurderer om utdrag "
             "fra en personalhåndbok oppfyller ett lovkrav."),
            (dict(PV, chunk_id="rule:x/1", framework="personvern"),
             "Du er en nøyaktig revisor. Du vurderer om utdrag fra en håndbok oppfyller ett krav."),
        ]:
            finding = gapcheck.judge_requirement(req, [], complete)
            self.assertEqual(complete.call_args.args[0], role + " " + gapcheck.OUTPUT)
            self.assertEqual(finding["chunk_id"], req["chunk_id"])

    def test_reasons_and_missing_flags(self):
        for flag, word in [("uses_cameras", "kameraovervåking"), ("public_body", "offentlige organer"),
                           ("third_country", "utenfor EØS")]:
            req = dict(PV, applies_when={flag: True})
            self.assertTrue(applies(req, {}))
            self.assertEqual(gapcheck.not_applicable_reason(req, {}), "")
            self.assertIn(word, gapcheck.not_applicable_reason(req, {flag: False}))

    def test_union_preserves_hms_and_includes_gdpr(self):
        for cid in ["LOV-2005-06-17-62/§2-1#2", "FOR-1996-12-06-1127/§5", GDPR,
                    "LOV-2018-06-15-38/§6", "FOR-2018-07-02-1107/§4", "FOR-2018-07-02-1108/§2"]:
            self.assertEqual(prefer_core([(CID, 2), (cid, 1)], 1), [(cid, 1)])
            self.assertEqual(core_first([CID, cid]), ([cid], [CID]))

    def test_only_chapter_nine_is_privacy_core(self):
        other, control = "LOV-2005-06-17-62/§19-1", "LOV-2005-06-17-62/§9-2#2"
        self.assertEqual(core_first([other, control], CORE_DOCS["personvern"]), ([control], [other]))
        self.assertEqual(core_first([other, control], CORE_DOCS["hms"]), ([other, control], []))


class ScriptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        books = self.root / "testsets/handbooks"
        books.mkdir(parents=True)
        (self.root / "requirements").mkdir()
        (self.root / "data").mkdir()
        (self.root / "data/chunks.jsonl").write_text(
            "\n".join(json.dumps(dict(CHUNK, id=cid)) for cid in (CID, GDPR)), encoding="utf8")
        for name, req in [("hms", REQ), ("personvern", PV)]:
            (self.root / f"requirements/{name}.json").write_text(json.dumps([req]), encoding="utf8")
        for hid in "ABCEF":
            sheet = dict(SHEET, handbook=hid)
            if hid in "EF":
                sheet.update(framework="personvern", uses_cameras=hid == "E", public_body=False,
                             third_country=False, requirements=[dict(SHEET["requirements"][0], chunk_id=GDPR,
                             status="missing" if hid == "E" else "not_applicable")])
            (books / f"{hid}.answers.json").write_text(json.dumps(sheet), encoding="utf8")
            (books / f"{hid}.md").write_text(f"# {hid}-1 Rutiner\nTekst.", encoding="utf8")
        self.chat = Mock(prompt_tokens=0, output_tokens=0)
        self.chat.complete_json.return_value = {"status": "missing"}

    def app(self):
        with (patch.object(serve, "ROOT", self.root), patch.object(serve, "DATA", self.root / "data"),
              patch.object(serve, "SbertEncoder"), patch.object(serve.EmbeddingIndex, "load"),
              patch.object(serve, "OllamaChat", return_value=self.chat), patch.dict("os.environ")):
            app = serve.load_app("fixture")
        app.make_searcher = lambda passages: Search([])
        self.chat.complete_json.reset_mock()
        return app

    def test_examples_and_demo(self):
        app = self.app()
        examples = app.route("GET", "/api/examples")[1]["examples"]
        self.assertEqual([e["id"] for e in examples], list("ABCEF"))
        self.assertEqual(examples[-1]["counts"], {"not_applicable": 1})
        self.assertFalse(self.chat.complete_json.called)
        with patch.object(export_demo, "answer_question", return_value={
                "status": "ok", "sources": [GDPR], "not_covered": False, "answer": "Svar"}):
            export_demo.export(app, [dict(QUESTION, id="q101", relevant_ids=[GDPR])], self.root, "abc")
        demo = json.loads((self.root / "demo.json").read_text(encoding="utf8"))
        self.assertEqual(demo["questions"][0]["citations"], [GDPR])
        self.assertEqual([b["findings"][0]["chunk_id"] for b in demo["examples"]], [CID]*3 + [GDPR]*2)
        self.assertEqual(demo["examples"][-1]["findings"][0]["status"], "not_applicable")

    def test_gap_script(self):
        for hid, status in [("E", "missing"), ("F", "not_applicable")]:
            with (patch.object(gap_check, "ROOT", self.root), patch.object(gap_check, "SbertEncoder"),
                  patch.object(gap_check, "handbook_searcher", return_value=Search([])),
                  patch.object(gap_check, "OllamaChat", return_value=self.chat), patch("builtins.print"),
                  patch.object(sys, "argv", ["gap", "--handbook", hid, "--model", "fixture"])):
                gap_check.main()
            report = json.loads((self.root / f"data/results/gap_fixture_{hid}.json").read_text(encoding="utf8"))
            self.assertEqual(report["findings"][0]["chunk_id"], GDPR)
            self.assertEqual(report["findings"][0]["status"], status)
        self.assertIn("personvernrevisor", self.chat.complete_json.call_args.args[0])

    def test_question_path_and_default(self):
        for args, name in [([], "questions.jsonl"), (["--questions", "questions-personvern.jsonl"],
                                                    "questions-personvern.jsonl")]:
            with (patch.object(sys, "argv", ["evaluate", "--judge-only", "run.json", *args]),
                  patch.object(testsets, "load_questions", return_value=[QUESTION]) as load,
                  patch.object(evaluate_answers, "judge_only"), patch.object(evaluate_answers, "OllamaChat")):
                evaluate_answers.main()
            self.assertEqual(load.call_args.args[0].name, name)

    def test_export_combines_question_files(self):
        with (patch.object(sys, "argv", ["export"]), patch.object(export_demo, "load_app"),
              patch.object(export_demo, "load_questions", side_effect=[[QUESTION], [dict(QUESTION, id="q130")]]) as load,
              patch.object(export_demo, "export") as export, patch("builtins.print"),
              patch.object(export_demo.subprocess, "check_output", return_value="abc")):
            export_demo.main()
        self.assertEqual([c.args[0].name for c in load.call_args_list], ["questions.jsonl", "questions-personvern.jsonl"])
        self.assertEqual([q["id"] for q in export.call_args.args[1]], ["q1", "q130"])
