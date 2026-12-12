"""Answer a law question from the top chunks, with citations (PLAN item 5b).

No network: ``complete_json(system, user) -> dict`` and ``searcher.search(query, k)``
are passed in.
"""

from rag.llm import ask_checked

MAX_CHUNK_CHARS = 1800

SYSTEM = (
    "Du svarer på spørsmål om norsk lovgivning, og du bruker bare kildene du får. "
    "Svar bare med JSON: {\"answer\": \"...\", \"sources\": [id, ...], \"not_covered\": true|false}. "
    "Svar på samme språk som spørsmålet (bokmål, nynorsk eller engelsk). "
    "I \"sources\" tar du bare med id-ene til kildene (høyst to eller tre) som svaret ditt faktisk bygger på, "
    "skrevet nøyaktig som foran hver kilde, men uten hakeparentesene. "
    "Hvis kildene ikke inneholder svaret, sett not_covered til true, la sources være tom, "
    "og si i answer at kildene ikke dekker spørsmålet. Ikke gjett og ikke bruk kunnskap utenfor kildene."
)


def citation_line(chunk):
    part = f" (del {chunk['part']})" if chunk.get("part") else ""
    return f"{chunk.get('short_title') or chunk.get('doc_title', '')} {chunk.get('paragraph', '')}{part}".strip()


def build_prompt(question, shown):
    """shown: list of chunk dicts."""
    parts = "\n\n".join(f"[{c['id']}] {citation_line(c)}\n{c['text'][:MAX_CHUNK_CHARS]}" for c in shown)
    return f"Spørsmål: {question}\n\nKilder:\n{parts}"


def _check(reply):
    if not isinstance(reply.get("answer"), str):
        return "answer is not a string"
    if not isinstance(reply.get("sources", []), list):
        return "sources is not a list"
    if not isinstance(reply.get("not_covered", False), bool):
        return "not_covered is not true/false"
    return None


def answer_question(question, searcher, chunks_by_id, complete_json, k=8):
    hits = searcher.search(question, k)
    shown = [chunks_by_id[i] for i, _ in hits if i in chunks_by_id]
    shown_ids = [c["id"] for c in shown]
    base = {"question": question, "shown": shown_ids}
    reply, error = ask_checked(complete_json, SYSTEM, build_prompt(question, shown), _check)
    if reply is None:
        return {**base, "status": "error", "answer": "", "sources": [], "not_covered": False,
                "dropped": [], "error": error}
    given = [str(s).strip().strip("[]").strip() for s in reply.get("sources", [])]
    sources = []
    for s in given:
        if s in shown_ids and s not in sources:
            sources.append(s)
    dropped = [s for s in given if s not in shown_ids]
    not_covered = bool(reply.get("not_covered", False)) or not sources
    if not_covered:
        sources = []
    return {**base, "status": "ok", "answer": reply["answer"], "sources": sources,
            "citations": [{"id": s, "citation": citation_line(chunks_by_id[s]), "url": chunks_by_id[s].get("url", "")}
                          for s in sources],
            "not_covered": not_covered, "dropped": dropped}
