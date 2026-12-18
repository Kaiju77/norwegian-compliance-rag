"""Gap check: judge each requirement against a handbook's passages.

No network: the model is a ``complete_json(system, user) -> dict`` callable and
the searcher is any object with ``search(query, k) -> [(passage_id, score)]``.
"""

from rag.embed import EmbeddingIndex, Hybrid
from rag.bm25 import BM25Index
from rag.evaluate import requirement_query
from rag.handbooks import split_any
from rag.llm import ask_checked
from rag.requirements import applies
from rag.testsets import FRAMEWORKS

STATUSES = ("covered", "partial", "missing")
MAX_PASSAGE_CHARS = 1500

OUTPUT = (
    "Svar bare med JSON: {\"status\": \"covered\"|\"partial\"|\"missing\", \"passages\": [id, ...], "
    "\"reason\": \"én setning på bokmål\"}. "
    "covered = kravet er oppfylt i sin helhet; partial = noe av kravet mangler; "
    "missing = utdragene oppfyller ikke kravet. "
    "I \"passages\" skal du bare ta med id-ene til utdragene som faktisk viser at kravet er oppfylt "
    "(tom liste ved missing). Bruk bare id-er fra utdragene du får."
)


SYSTEMS = {name: framework.role + " " + OUTPUT for name, framework in FRAMEWORKS.items()}
SYSTEM = SYSTEMS["hms"]
RULE_SYSTEM = (
    "Du er en nøyaktig revisor. Du vurderer om utdrag fra en håndbok oppfyller ett krav. "
    + OUTPUT
)


def handbook_searcher(encoder, passages):
    """Hybrid-bge-m3 at equal weight (PLAN item 4 choice) over [(id, heading, text)]."""
    items = [(pid, f"{heading} {text}") for pid, heading, text in passages]
    return Hybrid([BM25Index(items), EmbeddingIndex.from_items(encoder, items)])


def not_applicable_reason(req, company):
    """Bokmål reason why a requirement does not apply to a company (mirrors requirements.applies)."""
    rule = req.get("applies_when") or {}
    reasons = []
    if "min_employees" in rule and company.get("employees", 0) < rule["min_employees"]:
        reasons.append(f"Gjelder bare virksomheter med minst {rule['min_employees']} arbeidstakere "
                       f"(virksomheten har {company.get('employees', 0)}).")
    if "special_danger" in rule and bool(company.get("special_danger", True)) != rule["special_danger"]:
        reasons.append("Gjelder bare virksomheter med særlig fare for liv eller helse (virksomheten har ikke det)."
                       if rule["special_danger"] else
                       "Gjelder bare virksomheter uten særlig fare for liv eller helse (virksomheten har det).")
    for flag, condition in (
        ("uses_cameras", "bruker kameraovervåking"),
        ("public_body", "er offentlige organer"),
        ("third_country", "overfører personopplysninger til land utenfor EØS"),
    ):
        if flag in rule and bool(company.get(flag, True)) != rule[flag]:
            negation = "" if rule[flag] else "ikke "
            reasons.append(f"Gjelder bare virksomheter som {negation}{condition}.")
    return " ".join(reasons)


def build_prompt(req, shown):
    """shown: list of (passage_id, heading, text)."""
    parts = "\n\n".join(f"[{pid}] {heading}\n{text[:MAX_PASSAGE_CHARS]}" for pid, heading, text in shown)
    label = "Krav" if req["chunk_id"].startswith("rule:") else "Lovkrav"
    return (
        f"{label} ({req['citation']}): {' … '.join(req['law_text'])}\n"
        f"Hva håndboka må vise: {req['requirement']}\n"
        f"Se etter: {', '.join(req['evidence'])}\n\n"
        f"Utdrag fra håndboka:\n{parts}"
    )


def _check(reply):
    if reply.get("status") not in STATUSES:
        return f"status {reply.get('status')!r} is not one of {STATUSES}"
    if not isinstance(reply.get("passages", []), list):
        return "passages is not a list"
    return None


def judge_requirement(req, shown, complete_json):
    """Returns the finding for one requirement (without not_applicable handling)."""
    finding = {
        "req_id": req["id"], "chunk_id": req["chunk_id"], "point": req["point"],
        "citation": req["citation"], "url": req["url"], "law_text": list(req["law_text"]),
        "shown": [pid for pid, _, _ in shown],
    }
    system = RULE_SYSTEM if req["chunk_id"].startswith("rule:") else SYSTEMS[req.get("framework", "hms")]
    reply, error = ask_checked(complete_json, system, build_prompt(req, shown), _check)
    if reply is None:
        return {**finding, "status": "error", "passages": [], "reason": "", "error": error,
                "dropped": [], "flags": []}
    headings = {pid: h for pid, h, _ in shown}
    given = [str(p).strip().strip("[]").strip() for p in reply.get("passages", [])]
    valid, dropped = [], []
    for p in given:
        if p in headings and p not in valid:
            valid.append(p)
        elif p not in headings:
            dropped.append(p)
    status, flags = reply["status"], []
    if status == "missing":
        valid = []
    elif not valid:
        status = "partial"
        flags.append("no valid passage cited")
    return {**finding, "status": status, "passages": [{"id": p, "heading": headings[p]} for p in valid],
            "reason": str(reply.get("reason", "")), "dropped": dropped, "flags": flags}


def check_handbook(markdown, company, reqs, searcher, complete_json, k=8, on_finding=None):
    """Returns {'company', 'findings': [...]} with one finding per requirement."""
    passages = split_any(markdown)
    by_id = {pid: (pid, h, t) for pid, h, t in passages}
    findings = []
    for req in reqs:
        if not applies(req, company):
            findings.append({
                "req_id": req["id"], "chunk_id": req["chunk_id"], "point": req["point"],
                "citation": req["citation"], "url": req["url"], "law_text": list(req["law_text"]),
                "status": "not_applicable", "passages": [], "reason": not_applicable_reason(req, company), "shown": [],
                "dropped": [], "flags": [],
            })
        else:
            hits = searcher.search(requirement_query(req), k)
            shown = [by_id[pid] for pid, _ in hits if pid in by_id]
            findings.append(judge_requirement(req, shown, complete_json))
        if on_finding is not None:
            on_finding(findings[-1])
    return {"company": company, "findings": findings}
