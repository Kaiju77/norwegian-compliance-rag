"""Load and validate the hand-made test sets in ``testsets/``.

No network and no model calls. The validators return lists of error strings
(an empty list means everything is fine), so a script can print all problems
at once instead of stopping at the first one.
"""

import json
import re
from dataclasses import dataclass

LANGUAGES = ("nb", "nn", "en")
KINDS = ("lookup", "plain", "multi", "not_covered")
SPLITS = ("dev", "test")
STATUSES = ("covered", "partial", "missing", "not_applicable")

QUESTION_FIELDS = ("id", "question", "language", "kind", "relevant_ids", "answer", "split")
SHEET_FIELDS = ("handbook", "company", "employees", "sector", "requirements")
REQUIREMENT_FIELDS = ("chunk_id", "point", "status", "passages", "note")

IKF = "FOR-1996-12-06-1127"
AML = "LOV-2005-06-17-62"

# The agreed requirement list: the same keys (chunk id, point) on every answer
# sheet. Item 3 builds the requirement list for the gap check from these keys.
REQUIRED_KEYS = (
    [(f"{IKF}/§5", f"nr. {n}") for n in range(1, 9)]
    + [(f"{IKF}/§5", "skriftlig dokumentasjon nr. 4-8")]
    + [(f"{AML}/§3-1", f"(2) {letter}") for letter in "abcdefgh"]
    + [(f"{AML}/§3-2", point) for point in ("(1) a", "(1) b", "(1) c", "(2)", "(3)")]
    + [
        (f"{AML}/§2A-6", "(1)"),
        (f"{AML}/§3-3", "(1)"),
        (f"{AML}/§3-5", "(1)"),
        (f"{AML}/§4-3", "(1), (5)"),
        (f"{AML}/§5-1", "(1)"),
        (f"{AML}/§6-1", "(1)"),
        (f"{AML}/§7-1", "(1)"),
    ]
)

# Personvern for employee data (PLAN item 11): keys of requirements/personvern.json.
POL = "LOV-2018-06-15-38"
GDPR = POL + "/gdpr/a"
KAMERA = "FOR-2018-07-02-1107"
EPOST = "FOR-2018-07-02-1108"
PERSONVERN_KEYS = (
    (f"{GDPR}5", "nr. 1 b, c"), (f"{GDPR}5", "nr. 1 e"), (f"{GDPR}6", "nr. 1"),
    (f"{POL}/§6", "(1)"), (f"{AML}/§9-3", "(1)"), (f"{GDPR}10", "(1)"), (f"{POL}/§12", "(1)"),
    (f"{GDPR}13", "nr. 1, 2"), (f"{GDPR}15", "nr. 1, 3"), (f"{GDPR}12", "nr. 3"),
    (f"{GDPR}16", "(1)"), (f"{GDPR}17", "nr. 1"), (f"{GDPR}30", "nr. 1"), (f"{GDPR}28", "nr. 1, 3"),
    (f"{GDPR}32", "nr. 1, 4"), (f"{GDPR}33", "nr. 1, 5"), (f"{GDPR}34", "nr. 1"), (f"{GDPR}35", "nr. 1"),
    (f"{GDPR}37", "nr. 1"), (f"{GDPR}46", "nr. 1"),
    (f"{AML}/§9-1", "(1)"), (f"{AML}/§9-2", "(1), (3)"), (f"{AML}/§9-2", "(2)"),
    (f"{EPOST}/§2", "(1), (2)"), (f"{EPOST}/§3", "(1), (3), (4)"), (f"{EPOST}/§4", "(1), (2)"),
    (f"{KAMERA}/§4", "(1)"), (f"{KAMERA}/§6", "(1)"),
)

# A framework is a requirement file and its key list. An answer sheet names its
# framework in an optional "framework" field; a missing field means "hms".
@dataclass(frozen=True)
class Framework:
    name: str
    file: str
    keys: tuple
    role: str
    label: str


FRAMEWORKS = {
    "hms": Framework("hms", "requirements/hms.json", REQUIRED_KEYS,
                     "Du er en nøyaktig HMS-revisor. Du vurderer om utdrag fra en HMS-håndbok oppfyller ett lovkrav. "
                     "Hvis utdragene dekker kravet bare for én situasjon (for eksempel omorganisering), bare viser "
                     "til et annet dokument, eller bare sier at noe er planlagt, er svaret partial, ikke covered.",
                     "HMS"),
    "personvern": Framework("personvern", "requirements/personvern.json", PERSONVERN_KEYS,
                            "Du er en nøyaktig personvernrevisor. Du vurderer om utdrag fra en personalhåndbok "
                            "oppfyller ett lovkrav. Gå gjennom hver del av «Hva håndboka må vise» for seg: covered bare når "
                            "hver del står i utdragene. En frist eller lagringstid som er lengre enn loven tillater, "
                            "eller innsamling, tilgang eller overvåking som går lenger enn loven tillater, oppfyller "
                            "ikke kravet. Det som er planlagt eller under arbeid, teller ikke.", "Personvern"),
}
FRAMEWORK_KEYS = {name: framework.keys for name, framework in FRAMEWORKS.items()}
EXAMPLES = "ABCEF"  # D has a separate answer sheet for uploaded rules.


def sheet_framework(sheet):
    return sheet.get("framework", "hms")


HANDBOOK_FIRST_LINE = "SYNTETISK EKSEMPEL – oppdiktet virksomhet, laget for testing."
HANDBOOK_MIN_WORDS = 1500
HANDBOOK_MAX_WORDS = 3000

_HEADING = re.compile(r"^#{1,6}\s+([A-Z]-\d+(?:\.\d+)*)\b", re.MULTILINE)
_QUESTION_ID = re.compile(r"^q\d{3,}$")


def load_questions(path):
    """Read a questions.jsonl file into a list of dicts (UTF-8, blank lines skipped)."""
    questions = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                questions.append(json.loads(line))
    return questions


def load_answer_sheet(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def handbook_passage_ids(markdown_text):
    """Passage ids from headings like ``## A-3.2 Risikovurdering``, in order."""
    return _HEADING.findall(markdown_text)


def validate_questions(questions, chunk_ids):
    chunk_ids = set(chunk_ids)
    errors = []
    seen = set()
    for i, q in enumerate(questions, start=1):
        qid = q.get("id")
        label = qid if isinstance(qid, str) and qid else f"line {i}"
        for field in QUESTION_FIELDS:
            if field not in q:
                errors.append(f"{label}: missing field '{field}'")
        if qid is not None:
            if not isinstance(qid, str) or not _QUESTION_ID.match(qid):
                errors.append(f"{label}: bad id format (expected q001)")
            if qid in seen:
                errors.append(f"{label}: duplicate question id")
            seen.add(qid)
        if not str(q.get("question", "")).strip() and "question" in q:
            errors.append(f"{label}: empty question")
        if not str(q.get("answer", "")).strip() and "answer" in q:
            errors.append(f"{label}: empty answer")
        if "language" in q and q["language"] not in LANGUAGES:
            errors.append(f"{label}: bad language {q['language']!r}")
        if "split" in q and q["split"] not in SPLITS:
            errors.append(f"{label}: bad split {q['split']!r}")
        kind = q.get("kind")
        if "kind" in q and kind not in KINDS:
            errors.append(f"{label}: bad kind {kind!r}")
        ids = q.get("relevant_ids")
        if "relevant_ids" in q:
            if not isinstance(ids, list):
                errors.append(f"{label}: relevant_ids must be a list")
                continue
            if kind == "not_covered" and ids:
                errors.append(f"{label}: not_covered question must have no relevant_ids")
            if kind in KINDS and kind != "not_covered" and not ids:
                errors.append(f"{label}: {kind} question needs relevant_ids")
            if len(set(ids)) != len(ids):
                errors.append(f"{label}: duplicate relevant_ids")
            for cid in ids:
                if cid not in chunk_ids:
                    errors.append(f"{label}: unknown chunk id {cid}")
    return errors


def validate_answer_sheet(sheet, passage_ids, chunk_ids):
    chunk_ids = set(chunk_ids)
    passage_ids = set(passage_ids)
    errors = []
    for field in SHEET_FIELDS:
        if field not in sheet:
            errors.append(f"sheet: missing field '{field}'")
    keys = FRAMEWORK_KEYS.get(sheet_framework(sheet))
    if keys is None:
        return errors + [f"sheet: unknown framework {sheet_framework(sheet)!r}"]
    seen = set()
    for i, req in enumerate(sheet.get("requirements", []), start=1):
        key = (req.get("chunk_id"), req.get("point"))
        label = f"requirement {i} {key[0]} {key[1]}"
        for field in REQUIREMENT_FIELDS:
            if field not in req:
                errors.append(f"{label}: missing field '{field}'")
        if key in seen:
            errors.append(f"{label}: duplicate requirement key")
        seen.add(key)
        if key not in keys:
            errors.append(f"{label}: key is not in the agreed requirement list")
        if req.get("chunk_id") not in chunk_ids:
            errors.append(f"{label}: unknown chunk id {req.get('chunk_id')}")
        status = req.get("status")
        passages = req.get("passages", [])
        if "status" in req and status not in STATUSES:
            errors.append(f"{label}: bad status {status!r}")
        if status == "missing" and passages:
            errors.append(f"{label}: missing requirement must have no passages")
        if status in ("covered", "partial") and not passages:
            errors.append(f"{label}: {status} requirement needs passages")
        if status == "partial" and not str(req.get("note", "")).strip():
            errors.append(f"{label}: partial requirement needs a note")
        for pid in passages:
            if pid not in passage_ids:
                errors.append(f"{label}: unknown passage id {pid}")
    for key in keys:
        if key not in seen:
            errors.append(f"sheet: requirement {key[0]} {key[1]} is missing from the sheet")
    return errors


def validate_handbook(markdown_text):
    """Checks on the handbook file itself: marker line, invented name, length, headings."""
    errors = []
    lines = markdown_text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != HANDBOOK_FIRST_LINE:
        errors.append("handbook: first line must be the SYNTETISK EKSEMPEL marker")
    if "Eksempel" not in markdown_text:
        errors.append("handbook: company name must contain 'Eksempel'")
    words = len(markdown_text.split())
    if not HANDBOOK_MIN_WORDS <= words <= HANDBOOK_MAX_WORDS:
        errors.append(f"handbook: {words} words, expected {HANDBOOK_MIN_WORDS}-{HANDBOOK_MAX_WORDS}")
    ids = handbook_passage_ids(markdown_text)
    if not ids:
        errors.append("handbook: no passage ids found in headings")
    if len(set(ids)) != len(ids):
        errors.append("handbook: duplicate passage ids")
    return errors


# Hand-made rule documents (PLAN item 10): testsets/rules/<doc>.md with a hand
# requirement list <doc>.requirements.json, and handbook answer sheets that
# name their rule documents under "sources" instead of using REQUIRED_KEYS.

RULE_FIRST_LINE_START = "SYNTETISK EKSEMPEL – oppdiktet"
RULE_REQUIREMENT_FIELDS = (
    "id", "chunk_id", "point", "citation", "law_text", "requirement",
    "evidence", "applies_when", "url",
)
_RULE_HEADING = re.compile(r"^#{1,6}\s+(§\s*\d+\w*|\d+(?:\.\d+)*)\s", re.MULTILINE)
_NEXT_HEADING = re.compile(r"^#{1,6}\s", re.MULTILINE)


def rule_clause_texts(markdown_text):
    """{number: text} for numbered headings such as ``### 4.2 X`` or ``## § 3 X``.

    A simple splitter for validating the hand lists; the real one is
    ``rag.rules.split_clauses``.
    """
    out = {}
    for m in _RULE_HEADING.finditer(markdown_text):
        number = re.sub(r"§\s*", "§ ", m.group(1))
        line_end = markdown_text.find("\n", m.start())
        nxt = _NEXT_HEADING.search(markdown_text, line_end + 1)
        out[number] = markdown_text[line_end + 1:nxt.start() if nxt else len(markdown_text)].strip()
    return out


def validate_rule_list(doc_name, markdown_text, reqs):
    errors = []
    if not markdown_text.startswith(RULE_FIRST_LINE_START):
        errors.append(f"{doc_name}: first line must start with '{RULE_FIRST_LINE_START}'")
    clauses = rule_clause_texts(markdown_text)
    seen = set()
    for i, req in enumerate(reqs, start=1):
        label = f"{doc_name} requirement {i} {req.get('id')}"
        for field in RULE_REQUIREMENT_FIELDS:
            if field not in req:
                errors.append(f"{label}: missing field '{field}'")
        if req.get("id") in seen:
            errors.append(f"{label}: duplicate id")
        seen.add(req.get("id"))
        point = req.get("point")
        if point not in clauses:
            errors.append(f"{label}: unknown clause {point}")
            continue
        if req.get("chunk_id") != f"rule:{doc_name}/{point.replace(' ', '')}":
            errors.append(f"{label}: chunk_id does not match clause {point}")
        if not req.get("law_text"):
            errors.append(f"{label}: needs at least one quote")
        for quote in req.get("law_text", []):
            if quote not in clauses[point]:
                errors.append(f"{label}: quote not found verbatim in clause {point}")
    return errors


def validate_rule_sheet(sheet, passage_ids, rule_lists):
    """Check a handbook answer sheet against hand rule lists ({doc: reqs})."""
    passage_ids = set(passage_ids)
    errors = []
    for field in SHEET_FIELDS + ("sources",):
        if field not in sheet:
            errors.append(f"sheet: missing field '{field}'")
    expected = {}
    for doc in sheet.get("sources", []):
        if doc not in rule_lists:
            errors.append(f"sheet: unknown source {doc}")
            continue
        for r in rule_lists[doc]:
            expected[r["id"]] = (r["chunk_id"], r["point"])
    seen = set()
    for i, req in enumerate(sheet.get("requirements", []), start=1):
        rid = req.get("id")
        label = f"requirement {i} {rid}"
        for field in ("id",) + REQUIREMENT_FIELDS:
            if field not in req:
                errors.append(f"{label}: missing field '{field}'")
        if rid not in expected:
            errors.append(f"{label}: not in the hand rule lists")
        elif expected[rid] != (req.get("chunk_id"), req.get("point")):
            errors.append(f"{label}: chunk_id/point differ from the hand list")
        if rid in seen:
            errors.append(f"{label}: duplicate id")
        seen.add(rid)
        status = req.get("status")
        passages = req.get("passages", [])
        if status not in STATUSES:
            errors.append(f"{label}: invalid status {status!r}")
        if status == "missing" and passages:
            errors.append(f"{label}: missing requirement must have no passages")
        if status in ("covered", "partial") and not passages:
            errors.append(f"{label}: {status} requirement needs passages")
        for pid in passages:
            if pid not in passage_ids:
                errors.append(f"{label}: unknown passage id {pid}")
    for rid in expected:
        if rid not in seen:
            errors.append(f"sheet: no status for {rid}")
    return errors
