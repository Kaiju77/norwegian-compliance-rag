"""Local API. Only the HTTP adapter deals with sockets."""

import base64
import json
import re
import secrets
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from rag.answer import answer_question, citation_line
from rag.docx import read_docx
from rag.evaluate import gap_scores
from rag.gapcheck import check_handbook
from rag.handbooks import split_any
from rag.pdf import pdf_to_text
from rag.requirements import sheet_company
from rag.testsets import FRAMEWORKS, sheet_framework
from rag.rules import document_title, NUMBER, clause_id, extract_requirements, requirement, split_clauses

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
        raise ValueError("Velg en fil.")
    ext = Path(name).suffix.lower()
    if ext not in {".docx", ".md", ".txt", ".pdf"}:
        raise ValueError("Velg en Word-fil (.docx), PDF eller tekstfil (.md eller .txt).")
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError("Kan ikke lese filen.") from None
    if len(data) > MAX_FILE:
        raise ValueError(TOO_LARGE)
    if ext == ".pdf":
        return pdf_to_text(data)
    try:
        text = read_docx(data) if ext == ".docx" else data.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError
        return text
    except ValueError as e:
        raise ValueError("Kan ikke lese filen. Bruk Word eller tekst i UTF-8.") from e


def reviewed_list(source, items):
    """Validate portable lists and edits alike. Only source text can verify a quote."""
    doc, title, clauses = (source.get(k) for k in ("doc", "title", "clauses"))
    if (not isinstance(doc, str) or not re.fullmatch(r"[\w.-]+", doc) or doc in FRAMEWORKS
            or not isinstance(title, str) or not title.strip()
            or not isinstance(clauses, list) or not isinstance(items, list) or not items):
        raise ValueError("Velg en gyldig liste med minst ett krav.")
    lookup = {}
    for clause in clauses:
        if (not isinstance(clause, (list, tuple)) or len(clause) != 4
                or not all(isinstance(v, str) for v in clause)):
            raise ValueError("Ugyldig punkt.")
        cid, point, heading, text = clause
        if cid != clause_id(doc, point) or cid in lookup or not re.fullmatch(NUMBER, point, re.I):
            raise ValueError("Ugyldig punktnummer.")
        lookup[cid] = clause
    rows = []
    for i, item in enumerate(items, 1):
        cid = item.get("chunk_id") if isinstance(item, dict) else None
        if not isinstance(cid, str) or cid not in lookup:
            raise ValueError(f"Velg et punkt for krav {i}.")
        quotes = item.get("law_text", [])
        if not isinstance(quotes, list) or len(quotes) > 1:
            raise ValueError("Ugyldig sitat.")
        quote = item.get("quote", quotes[0] if quotes else "")
        if not isinstance(quote, str):
            raise ValueError("Ugyldig sitat.")
        row = requirement(lookup[cid], title, i, {**item, "quote": quote})
        if quote and row["unquoted"]:
            raise ValueError(f"Sitatet i krav {i} finnes ikke i punkt {row['point']}.")
        rows.append(row)
    return {"doc": doc, "title": title, "clauses": clauses, "requirements": rows}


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
        self.drafts = {}
        self.approved = {}
        self.clauses = {}
        self.state_lock = threading.Lock()

    def route(self, method, path, body=None):
        if method == "GET":
            if path == "/api/rules":
                with self.state_lock:
                    return 200, [{"doc": doc, "title": r["title"], "count": len(r["requirements"])}
                                 for doc, r in self.approved.items()]
            if path.startswith("/api/rules/"):
                with self.state_lock:
                    source = self.approved.get(unquote(path.removeprefix("/api/rules/")))
                    if source:
                        return 200, source
            if path == "/api/examples":
                return 200, {"total": len(self.reqs), "examples": [
                    {"id": hid, "name": sheet["company"], **sheet_company(sheet),
                     "framework": sheet_framework(sheet), "label": FRAMEWORKS[sheet_framework(sheet)].label,
                     "counts": Counter(r["status"] for r in sheet["requirements"])}
                    for hid, (_, sheet) in self.examples.items()]}
            if path.startswith("/api/chunk/"):
                cid = unquote(path.removeprefix("/api/chunk/"))
                with self.state_lock:
                    if cid in self.clauses:
                        return 200, self.clauses[cid]
                chunk = self.chunks.get(cid)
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
            if path in ("/api/rules/upload", "/api/rules/approve", "/api/rules/import"):
                try:
                    return 200, self.rules(path, body)
                except ValueError as e:
                    return 400, {"error": str(e)}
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

    def rules(self, path, body):
        if path == "/api/rules/upload":
            text = upload(body)
            name = Path(body["filename"]).stem.strip() or "Regelverk"
            doc = re.sub(r"[^\w.-]+", "-", name).strip(".-") or "regelverk"
            if doc in FRAMEWORKS:
                doc += "-regler"
            with self.state_lock:
                if doc in self.approved:
                    raise ValueError("Listen finnes allerede. Gi filen et annet navn.")
            clauses = split_clauses(text, doc)
            title = document_title(text, name)
            if not clauses:
                raise ValueError("Fant ingen nummererte punkter. Bruk overskrifter som 4.2 eller § 3.")
            try:
                with self.model_lock:
                    rows = extract_requirements(clauses, title, self.complete_json)
            except (ValueError, OSError):
                raise ValueError(MODEL_ERROR) from None
            key = secrets.token_hex(16)
            source = {"doc": doc, "title": title, "clauses": clauses}
            with self.state_lock:
                self.drafts[key] = source
            return {**source, "draft": key, "requirements": rows}

        key = None
        source = body
        if path == "/api/rules/approve":
            key = body.get("draft")
            with self.state_lock:
                source = self.drafts.get(key) if isinstance(key, str) else None
            if not source:
                raise ValueError("Last opp regelverket på nytt.")
        result = reviewed_list(source, body.get("requirements"))
        doc = result["doc"]
        if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_BODY:
            raise ValueError("Listen med kildetekst er for stor til å lagres.")
        with self.state_lock:
            if doc in self.approved:
                raise ValueError("Listen finnes allerede. Gi filen et annet navn.")
            self.approved[doc] = result
            for cid, point, heading, text in result["clauses"]:
                self.clauses[cid] = {"id": cid, "citation": f"{result['title']} {point}",
                                     "text": (heading + "\n" + text).strip(), "url": None}
            self.drafts.pop(key, None)
        return result

    def start(self, body):
        sources = body.get("sources", ["hms"])
        if (not isinstance(sources, list) or not sources or not all(isinstance(s, str) for s in sources)
                or len(set(sources)) != len(sources)):
            raise ValueError("Velg minst ett regelverk.")
        reqs = []
        with self.state_lock:
            for doc in sources:
                if doc in FRAMEWORKS:
                    reqs.extend(r for r in self.reqs if r.get("framework", "hms") == doc)
                elif doc in self.approved:
                    reqs.extend(self.approved[doc]["requirements"])
                else:
                    raise ValueError("Velg et godkjent regelverk.")
        hid = body.get("example")
        sheet = None
        if hid is not None:
            if not isinstance(hid, str) or hid not in self.examples or "file" in body:
                raise ValueError("Velg ett av eksemplene.")
            markdown, sheet = self.examples[hid]
            company = sheet_company(sheet)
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
        job = {"status": "queued", "total": len(reqs), "findings": []}
        with self.state_lock:
            self.jobs[key] = job
        args = (job, markdown, company, passages, hid or body.get("filename"),
                sheet if sheet and sources == [sheet_framework(sheet)] else None, reqs)
        threading.Thread(target=self.run, args=args, daemon=True).start()
        return key

    def run(self, job, markdown, company, passages, name, sheet, reqs):
        try:
            texts = {pid: text for pid, _, text in passages}
            requirements = {r["id"]: r["requirement"] for r in reqs}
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
                report = check_handbook(markdown, company, reqs, searcher, self.complete_json,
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
