"""Load and validate the hand-made requirement lists in ``requirements/`` (HMS, personvern).

No network and no model calls. ``validate_requirements`` returns a list of
error strings (an empty list means everything is fine).
"""

import json

from rag.testsets import FRAMEWORKS, REQUIRED_KEYS

FIELDS = (
    "id", "chunk_id", "point", "citation", "law_text",
    "requirement", "evidence", "applies_when", "url",
)
# Company flags an applies_when rule may name. A flag missing from the company
# info counts as True, so a requirement is never dropped by accident.
FLAGS = ("special_danger", "uses_cameras", "public_body", "third_country")
RULE_KEYS = ("min_employees",) + FLAGS + ("note",)


def load_requirements(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def framework_requirements(root, name):
    return [dict(req, framework=name) for req in load_requirements(root / FRAMEWORKS[name].file)]


def sheet_company(sheet):
    return {"employees": sheet["employees"], "special_danger": sheet.get("special_danger", True),
            **{flag: sheet[flag] for flag in FLAGS if flag in sheet}}


def _rule_errors(rule):
    if rule is None:
        return []
    if not isinstance(rule, dict):
        return ["applies_when must be null or an object"]
    errors = []
    for key in rule:
        if key not in RULE_KEYS:
            errors.append(f"applies_when: unknown rule {key!r}")
    if not any(k in rule for k in ("min_employees",) + FLAGS):
        errors.append("applies_when: needs min_employees or a company flag")
    if "min_employees" in rule:
        n = rule["min_employees"]
        if isinstance(n, bool) or not isinstance(n, int) or n < 1:
            errors.append("applies_when: min_employees must be a whole number >= 1")
    for flag in FLAGS:
        if flag in rule and not isinstance(rule[flag], bool):
            errors.append(f"applies_when: {flag} must be true or false")
    if not str(rule.get("note", "")).strip():
        errors.append("applies_when: needs a note")
    return errors


def validate_requirements(reqs, chunks_by_id, keys=REQUIRED_KEYS):
    errors = []
    seen_ids = set()
    seen_keys = []
    for i, req in enumerate(reqs, start=1):
        key = (req.get("chunk_id"), req.get("point"))
        label = f"requirement {i} {key[0]} {key[1]}"
        for field in FIELDS:
            if field not in req:
                errors.append(f"{label}: missing field '{field}'")
        rid = req.get("id")
        if rid in seen_ids:
            errors.append(f"{label}: duplicate id {rid}")
        seen_ids.add(rid)
        if key in seen_keys:
            errors.append(f"{label}: duplicate key")
        seen_keys.append(key)
        if key not in keys:
            errors.append(f"{label}: key is not in the agreed requirement list")
        for field in ("citation", "requirement"):
            if field in req and not str(req[field]).strip():
                errors.append(f"{label}: empty {field}")
        ev = req.get("evidence")
        if "evidence" in req and (
            not isinstance(ev, list) or not 2 <= len(ev) <= 4
            or not all(isinstance(e, str) and e.strip() for e in ev)
        ):
            errors.append(f"{label}: evidence must be 2-4 non-empty phrases")
        chunk = chunks_by_id.get(req.get("chunk_id"))
        if chunk is None:
            errors.append(f"{label}: unknown chunk id {req.get('chunk_id')}")
        else:
            if "url" in req and req["url"] != chunk.get("url"):
                errors.append(f"{label}: url does not match the chunk")
            excerpts = req.get("law_text")
            if "law_text" in req:
                if not isinstance(excerpts, list) or not excerpts or not all(
                    isinstance(x, str) and x.strip() for x in excerpts
                ):
                    errors.append(f"{label}: law_text must be a non-empty list of excerpts")
                else:
                    for x in excerpts:
                        if x not in chunk.get("text", ""):
                            errors.append(f"{label}: law_text is not found in the chunk: {x[:40]!r}")
        if "applies_when" in req:
            errors += [f"{label}: {e}" for e in _rule_errors(req["applies_when"])]
    for key in keys:
        if key not in seen_keys:
            errors.append(f"list: requirement {key[0]} {key[1]} is missing")
    expected = [k for k in keys if k in seen_keys]
    if [k for k in seen_keys if k in keys] != expected:
        errors.append("list: entries are not in the order of the agreed requirement list")
    return errors


def applies(req, company):
    """True if the requirement applies to a company (an answer sheet's fields).

    Reads ``employees`` and the optional flags in ``FLAGS``. A missing flag
    counts as True, so a requirement is never dropped by accident.
    """
    rule = req.get("applies_when")
    if not rule:
        return True
    if "min_employees" in rule and company.get("employees", 0) < rule["min_employees"]:
        return False
    for flag in FLAGS:
        if flag in rule and bool(company.get(flag, True)) != rule[flag]:
            return False
    return True
