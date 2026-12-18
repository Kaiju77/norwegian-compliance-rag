"""Build a self-contained snapshot using injected handbook and question runners."""

from rag.answer import citation_line
from rag.evaluate import answer_scores, gap_scores
from rag.handbooks import split_any
from rag.requirements import sheet_company
from rag.testsets import FRAMEWORKS, sheet_framework


def handbook(hid, markdown, sheet, requirements, check):
    company = sheet_company(sheet)
    framework = sheet_framework(sheet)
    passages = split_any(markdown)
    texts = {pid: text for pid, _, text in passages}
    expected = {(r["chunk_id"], r["point"]): r["status"] for r in sheet["requirements"]}
    report = check(markdown, company, passages, framework)
    findings = []
    for f in report["findings"]:
        if f["status"] == "error":
            raise ValueError(f"Gap check failed for {hid}, {f['req_id']}")
        findings.append({
            **f, "requirement": requirements[f["req_id"]],
            "expected": expected[f["chunk_id"], f["point"]],
            "passages": [{**p, "text": texts[p["id"]]} for p in f["passages"]],
        })
    return {"id": hid, "name": sheet["company"], "sector": sheet.get("sector", ""), **company,
            "framework": framework, "label": FRAMEWORKS[framework].label,
            "findings": findings, "scores": gap_scores(report, sheet)}


def prepared_question(q, answer):
    result = answer(q["question"])
    if result["status"] == "error":
        raise ValueError(f"Answer failed for {q['id']}")
    scores = answer_scores([result], [q])
    return {
        "id": q["id"], "split": q["split"], "language": q["language"],
        "question": q["question"], "reference": q["answer"], "answer": result["answer"],
        "citations": result["sources"], "see_also": [c["id"] for c in result.get("see_also", [])],
        "not_covered": result["not_covered"],
        "hit": bool(scores["citation_hit"]) if scores["answerable"] else None,
    }


def build_demo(examples, requirements, questions, chunks, check, answer, *, model, date, commit):
    """check(markdown, company, passages, framework) returns a gap report, answer(text) an answer_question result."""
    names = {r["id"]: r["requirement"] for r in requirements}
    books = [handbook(hid, text, sheet, names, check) for hid, (text, sheet) in examples.items()]
    prepared = [prepared_question(q, answer) for q in questions]
    cited = {f["chunk_id"] for book in books for f in book["findings"]}
    cited.update(cid for q in prepared for cid in q["citations"] + q["see_also"])
    sources = {}
    for cid in sorted(cited):
        chunk = chunks[cid]
        sources[cid] = {"id": cid, "citation": citation_line(chunk),
                        "text": chunk["text"], "url": chunk["url"]}
    return {"model": model, "date": date, "commit": commit,
            "examples": books, "questions": prepared, "chunks": sources}
