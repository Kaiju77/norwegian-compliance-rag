import base64
import threading
import time
import unittest
from unittest.mock import patch

from http.server import BaseHTTPRequestHandler

from rag.web import App, LocalServer, MAX_FILE
from scripts import serve
from tests.test_rules import tiny_pdf

CID = "L/§1"
CHUNK = {"id": CID, "text": "Hele teksten", "short_title": "Lov", "paragraph": "§ 1",
         "url": "https://lovdata.no/"}
REQ = {"id": "r1", "chunk_id": CID, "point": None, "citation": "Lov § 1", "url": CHUNK["url"],
       "law_text": ["Hele"], "requirement": "Vis rutinen.", "evidence": ["rutine"], "applies_when": None}
SHEET = {"company": "Kafé", "employees": 12, "special_danger": False,
         "requirements": [{"chunk_id": CID, "point": None, "status": "missing", "passages": []}]}


class Search:
    def __init__(self, ids):
        self.ids = ids

    def search(self, query, k):
        return [(pid, 1) for pid in self.ids[:k]]


def upload(data, name="rutiner.txt"):
    return {"filename": name, "file": base64.b64encode(data).decode(),
            "company": {"name": "Test", "employees": 4, "special_danger": False}}


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.app = App({CID: CHUNK}, [REQ], {"B": ("# B-1 HMS\nLes dette.", SHEET)}, Search([CID]),
                       lambda passages: Search([p[0] for p in passages]),
                       lambda *args: {"status": "covered", "passages": ["B-1"], "reason": "<test>"})

    def start(self, body):
        code, result = self.app.route("POST", "/api/gap", body)
        self.assertEqual(code, 202, result)
        return "/api/gap/" + result["job"]

    def finish(self, path):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            code, result = self.app.route("GET", path)
            self.assertEqual(code, 200)
            if result["status"] in ("done", "error"):
                return result
            time.sleep(.005)
        self.fail("Job did not finish")

    def test_example_scores_and_report(self):
        example = self.app.route("GET", "/api/examples")[1]["examples"][0]
        self.assertEqual(example["name"], "Kafé")
        result = self.finish(self.start({"example": "B"}))
        self.assertEqual(result["progress"], result["total"])
        self.assertEqual(result["scores"]["accuracy"], 0)
        row = result["findings"][0]
        self.assertEqual(row["expected"], "missing")
        self.assertEqual(row["passages"][0]["text"], "Les dette.")
        self.assertNotIn("text", result["report"]["findings"][0]["passages"][0])
        self.assertEqual(result["report"]["company"], {"employees": 12, "special_danger": False})

    def test_scores_require_only_the_examples_framework(self):
        cid = "LOV-2018-06-15-38/gdpr/a15"
        self.app.reqs.append(dict(REQ, framework="personvern", id="pv-01", chunk_id=cid))
        sheet = dict(SHEET, framework="personvern", uses_cameras=False,
                     requirements=[dict(SHEET["requirements"][0], chunk_id=cid)])
        self.app.examples["E"] = ("# E-1 Rutiner\nTekst.", sheet)
        for book, sources, scored in [
            ("E", ["personvern"], True), ("E", ["hms"], False), ("B", ["personvern"], False),
            ("E", ["hms", "personvern"], False), ("B", ["personvern", "hms"], False),
        ]:
            result = self.finish(self.start({"example": book, "sources": sources}))
            self.assertEqual(result["status"], "done")
            self.assertEqual(result["scores"] is not None, scored)
            self.assertEqual(len(result["findings"]), len(sources))
            self.assertEqual(result["findings"][0]["expected"] is not None, scored)

    def test_upload(self):
        self.app.complete_json = lambda *args: {"status": "partial", "passages": ["P1", "X"]}
        result = self.finish(self.start(upload(b"<b>abc</b>")))
        self.assertIsNone(result["scores"])
        row = result["findings"][0]
        self.assertEqual(row["passages"][0]["text"], "<b>abc</b>")
        self.assertEqual(row["dropped"], ["X"])

    def test_review_and_join_sources(self):
        self.app.complete_json = lambda *_: {"requirements": [{"requirement": "Test", "quote": "Oops"}]}
        post = lambda action, body: self.app.route("POST", "/api/rules/" + action, body)
        code, draft = post("upload", upload("## § 3 Bok\nArkiv".encode(), "Min bok.md"))
        self.assertEqual(code, 200)
        self.assertTrue(draft["requirements"][0]["unquoted"])
        self.assertEqual(self.app.route("GET", "/api/rules")[1], [])
        for sources in ([], ["Min-bok"], ["hms", "hms"]):
            self.assertEqual(self.app.route("POST", "/api/gap", {"example": "B", "sources": sources})[0], 400)
        row = {"chunk_id": "rule:Min-bok/§3", "requirement": "Lagre", "quote": "Oops"}
        edits = {"draft": draft["draft"], "requirements": [row]}
        self.assertEqual(post("approve", edits)[0], 400)
        row["quote"] = "Arkiv"
        edits["requirements"].append({"chunk_id": row["chunk_id"], "requirement": "Les"})
        self.assertEqual(post("approve", edits)[0], 200)
        saved = self.app.route("GET", "/api/rules/Min-bok")[1]
        self.assertTrue(saved["requirements"][1]["unquoted"])
        self.assertEqual(self.app.route("GET", "/api/chunk/rule%3AMin-bok%2F%C2%A73")[1]["text"], "Bok\nArkiv")
        self.assertEqual(post("import", saved)[0], 400)
        prompts = []

        def judge(system, user):
            prompts.append((system, user))
            return {"status": "missing", "passages": []}

        self.app.complete_json = judge
        result = self.finish(self.start({"example": "B", "sources": ["hms", "Min-bok"]}))
        self.assertEqual(result["total"], 3)
        self.assertIsNone(result["scores"])
        self.assertIn("lovkrav", prompts[0][0])
        self.assertTrue(prompts[0][1].startswith("Lovkrav"))
        self.assertNotIn("lovkrav", prompts[1][0])
        self.assertIn("Krav (Min bok § 3): Arkiv", prompts[1][1])
        fresh = App({}, [], {}, None, None, None)
        self.assertEqual(fresh.route("GET", "/api/rules")[1], [])
        self.assertEqual(fresh.route("POST", "/api/rules/import", saved), (200, saved))
        self.assertEqual(fresh.route("GET", "/api/chunk/" + row["chunk_id"])[0], 200)

    def test_multiple_lists_and_import_validation(self):
        for doc in ("A", "B"):
            cid = f"rule:{doc}/1"
            row = {"chunk_id": cid, "requirement": doc, "law_text": ["Feil"]}
            source = {"doc": doc, "title": doc, "clauses": [[cid, "1", "Tittel", "Tekst"]],
                      "requirements": [row]}
            self.assertEqual(self.app.route("POST", "/api/rules/import", source)[0], 400)
            row["law_text"] = ["Tekst"]
            self.assertEqual(self.app.route("POST", "/api/rules/import", source)[0], 200)
        result = self.finish(self.start({"example": "B", "sources": ["B", "A"]}))
        self.assertEqual([f["req_id"] for f in result["findings"]], ["B-01", "A-01"])
        self.assertIsNone(result["scores"])

    def test_pdf_uploads(self):
        self.assertEqual(self.finish(self.start(upload(tiny_pdf(), "test.pdf")))["status"], "done")
        self.app.complete_json = lambda *_: []
        code, draft = self.app.route("POST", "/api/rules/upload", upload(tiny_pdf(), "test.pdf"))
        self.assertEqual(code, 200)
        self.assertEqual(draft["clauses"][0][3], "Keep records.")
        self.assertEqual(draft["title"], "test")
        text = "# Eksempelstandard ES 100 – Krav\n## 4.2 Policy\nPolicyen skal skrives.".encode()
        code, draft = self.app.route("POST", "/api/rules/upload", upload(text, "fil 1.md"))
        self.assertEqual((draft["doc"], draft["title"]), ("fil-1", "Eksempelstandard ES 100"))

    def test_invalid_inputs(self):
        for body in [upload(b"x" * (MAX_FILE + 1)), upload(b""), upload(b"\xff"), upload(b"x", "x.pdf"),
                     upload(b"x\0x"), upload(b"# B-1 A\nA\n# B-1 B\nB"),
                     upload(b"x", "x.docx"), {"example": "../A"}, {"file": "!", "filename": "x.md"}]:
            self.assertEqual(self.app.route("POST", "/api/gap", body)[0], 400)
        self.assertEqual(self.app.route("POST", "/api/ask", {"question": " "})[0], 400)
        self.assertFalse(self.app.jobs)

    def test_ask_and_chunk(self):
        self.app.complete_json = lambda *args: {"answer": "Slik.", "sources": [CID]}
        code, result = self.app.route("POST", "/api/ask", {"question": "Hva gjelder?"})
        self.assertEqual(code, 200)
        self.assertEqual(result["citations"][0]["text"], CHUNK["text"])
        self.assertEqual(self.app.route("GET", "/api/chunk/L%2F%C2%A71"), (200, result["citations"][0]))
        self.assertEqual(self.app.route("GET", "/api/chunk/x")[0], 404)
        self.assertEqual(self.app.route("GET", "/api/gap/x")[0], 404)

    def test_model_offline(self):
        def offline(*args):
            raise OSError("offline")
        self.app.complete_json = offline
        row = self.finish(self.start({"example": "B"}))["findings"][0]
        self.assertEqual(row["status"], "error")
        self.assertIn("Ollama", row["error"])
        self.assertEqual(self.app.route("POST", "/api/ask", {"question": "Hva?"})[0], 503)

    def test_progress_while_model_is_busy(self):
        entered, release, asked = threading.Event(), threading.Event(), threading.Event()
        self.app.reqs = [REQ, dict(REQ, id="r2")]
        calls = []

        def answer(*args):
            calls.append(args)
            if len(calls) == 2:
                entered.set()
                release.wait(3)
            if len(calls) == 3:
                asked.set()
                return {"answer": "Ukjent", "not_covered": True}
            return {"status": "missing"}

        self.app.complete_json = answer
        path = self.start(upload(b"abc"))
        try:
            self.assertTrue(entered.wait(2))
            partial = self.app.route("GET", path)[1]
            self.assertEqual(partial["progress"], 1)
            thread = threading.Thread(target=self.app.route, args=("POST", "/api/ask", {"question": "Hva?"}))
            thread.start()
            self.assertFalse(asked.wait(.05))
        finally:
            release.set()
        thread.join(2)
        self.assertTrue(asked.is_set())
        self.assertEqual(self.finish(path)["progress"], 2)
        self.assertEqual(len(partial["findings"]), 1)

    @patch("scripts.serve.LocalServer")
    @patch("scripts.serve.load_app")
    def test_loopback(self, load, server):
        with patch("sys.argv", ["serve.py"]), patch("builtins.print"):
            serve.main()
        self.assertEqual(server.call_args.args[0], ("127.0.0.1", 8765))

    def test_taken_port_is_refused(self):
        with LocalServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as first:
            with self.assertRaises(OSError):
                LocalServer(("127.0.0.1", first.server_port), BaseHTTPRequestHandler)
