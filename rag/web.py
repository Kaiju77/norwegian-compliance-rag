"""Local API. Only the HTTP adapter deals with sockets."""

import base64
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from rag.answer import answer_question, citation_line
from rag.docx import read_docx
from rag.evaluate import gap_scores
from rag.gapcheck import check_handbook
from rag.handbooks import split_any

HOST = "127.0.0.1"
PORT = 8765
MAX_FILE = 2 * 1024 * 1024
MAX_BODY = 4 * ((MAX_FILE + 2) // 3) + 16384
TOO_LARGE = "Filen er for stor. Velg en fil på høyst 2 MB."
MODEL_ERROR = "Fikk ikke et gyldig svar. Kontroller at Ollama kjører, og prøv igjen."
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}



class LocalServer(ThreadingHTTPServer):
    """Refuses a port another program already uses. Python's default reuse flag lets two
    servers share a port on Windows, and the browser then reaches the wrong one."""
    allow_reuse_address = False
    allow_reuse_port = False


def upload(body):
    name = body.get("filename")
    encoded = body.get("file")
    if not isinstance(name, str) or not isinstance(encoded, str):
        raise ValueError("Velg en håndbok.")
    ext = Path(name).suffix.lower()
    if ext not in {".docx", ".md", ".txt"}:
        raise ValueError("Velg en Word-fil (.docx) eller en tekstfil (.md eller .txt).")
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError("Kan ikke lese filen.") from None
    if len(data) > MAX_FILE:
        raise ValueError(TOO_LARGE)
    try:
        text = read_docx(data) if ext == ".docx" else data.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError
        return text
    except ValueError as e:
        raise ValueError("Kan ikke lese filen. Bruk Word eller tekst i UTF-8.") from e


class App:
    def __init__(self, chunks, requirements, examples, law_searcher, make_searcher, complete_json,
                 model="qwen3.5:9b", tokens=lambda: (0, 0)):
        self.chunks = chunks
        self.reqs = requirements
        self.examples = examples  # id -> (markdown, answer sheet)
        self.law_searcher = law_searcher
        self.make_searcher = make_searcher
        self.complete_json = complete_json
        self.model = model
        self.tokens = tokens
        self.model_lock = threading.Lock()
        self.jobs = {}
        self.state_lock = threading.Lock()

    def route(self, method, path, body=None):
        if method == "GET":
            if path == "/api/examples":
                return 200, {"total": len(self.reqs), "examples": [
                    {"id": hid, "name": sheet["company"], "employees": sheet["employees"],
                     "special_danger": sheet.get("special_danger", True)}
                    for hid, (_, sheet) in self.examples.items()]}
            if path.startswith("/api/chunk/"):
                chunk = self.chunks.get(unquote(path.removeprefix("/api/chunk/")))
                if chunk:
                    return 200, {"id": chunk["id"], "text": chunk["text"],
                                 "citation": citation_line(chunk), "url": chunk.get("url", "")}
            if path.startswith("/api/gap/"):
                with self.state_lock:
                    job = self.jobs.get(path.removeprefix("/api/gap/"))
                    if job:
                        return 200, {**job, "findings": job["findings"].copy(),
                                     "progress": len(job["findings"])}
        if method == "POST":
            if not isinstance(body, dict):
                return 400, {"error": "Ugyldig forespørsel."}
            if path == "/api/gap":
                try:
                    return 202, {"job": self.start(body)}
                except ValueError as e:
                    return 400, {"error": str(e)}
            if path == "/api/ask":
                question = body.get("question")
                if not isinstance(question, str) or not question.strip():
                    return 400, {"error": "Skriv et spørsmål."}
                with self.model_lock:
                    result = answer_question(question.strip(), self.law_searcher, self.chunks, self.complete_json)
                if result["status"] == "error":
                    return 503, {**result, "error": MODEL_ERROR}
                for citation in result["citations"] + result["see_also"]:
                    citation["text"] = self.chunks[citation["id"]]["text"]
                return 200, result
        return 404, {"error": "Fant ikke det du ba om."}

    def start(self, body):
        hid = body.get("example")
        sheet = None
        if hid is not None:
            if not isinstance(hid, str) or hid not in self.examples or "file" in body:
                raise ValueError("Velg ett av eksemplene.")
            markdown, sheet = self.examples[hid]
            company = {"employees": sheet["employees"], "special_danger": sheet.get("special_danger", True)}
        else:
            markdown = upload(body)
            company = body.get("company")
            if (not isinstance(company, dict) or not isinstance(company.get("name"), str)
                    or not company["name"].strip() or type(company.get("employees")) is not int
                    or company["employees"] < 0 or type(company.get("special_danger")) is not bool):
                raise ValueError("Fyll ut opplysningene om virksomheten.")
        passages = split_any(markdown)
        if not passages:
            raise ValueError("Fant ingen tekstutdrag i håndboken.")
        if len({p[0] for p in passages}) != len(passages):
            raise ValueError("Flere utdrag har samme nummer. Gi dem ulike numre.")
        key = secrets.token_hex(16)
        job = {"status": "queued", "total": len(self.reqs), "findings": []}
        with self.state_lock:
            self.jobs[key] = job
        args = (job, markdown, company, passages, hid or body.get("filename"), sheet)
        threading.Thread(target=self.run, args=args, daemon=True).start()
        return key

    def run(self, job, markdown, company, passages, name, sheet):
        try:
            texts = {pid: text for pid, _, text in passages}
            requirements = {r["id"]: r["requirement"] for r in self.reqs}
            gold = {(r["chunk_id"], r["point"]): r["status"] for r in sheet["requirements"]} if sheet else {}

            def publish(f):
                # Keep display metadata out of the command-line report.
                row = {**f, "requirement": requirements[f["req_id"]],
                       "expected": gold.get((f["chunk_id"], f["point"])),
                       "passages": [{**p, "text": texts[p["id"]]} for p in f["passages"]]}
                if f["status"] == "error":
                    row["error"] = MODEL_ERROR
                with self.state_lock:
                    job["findings"].append(row)

            with self.model_lock:
                with self.state_lock:
                    job["status"] = "running"
                start = time.monotonic()
                before = self.tokens()
                searcher = self.make_searcher(passages)
                report = check_handbook(markdown, company, self.reqs, searcher, self.complete_json,
                                        k=8, on_finding=publish)
                used = [end - initial for end, initial in zip(self.tokens(), before)]
            scores = gap_scores(report, sheet) if sheet else None
            report.update(handbook=name, model=self.model, k=8, scores=scores,
                          seconds=round(time.monotonic() - start, 1), tokens=used)
            with self.state_lock:
                job.update(status="done", report=report, scores=scores)
        except Exception:
            with self.state_lock:
                job.update(status="error", error="Analysen mislyktes. Kontroller at modellen er tilgjengelig.")


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, result, mime="application/json"):
        data = result if isinstance(result, bytes) else json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def handle_route(self):
        host = f"{HOST}:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Origin", "http://" + host) != "http://" + host:
            return self.reply(403, {"error": "Bruk den lokale adressen."})
        path = urlsplit(self.path).path
        if self.command == "GET" and path in STATIC:
            name, mime = STATIC[path]
            return self.reply(200, (Path(__file__).resolve().parents[1] / "web" / name).read_bytes(), mime)
        body = None
        if self.command == "POST":
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 <= size <= MAX_BODY:
                    return self.reply(400, {"error": TOO_LARGE})
                if self.headers.get_content_type() != "application/json":
                    raise ValueError
                body = json.loads(self.rfile.read(size))
            except (ValueError, RecursionError):
                return self.reply(400, {"error": "Ugyldig forespørsel."})
        try:
            response = self.server.app.route(self.command, path, body)
        except Exception:
            response = 500, {"error": "Noe gikk galt. Prøv igjen."}
        self.reply(*response)

    do_GET = do_POST = handle_route
