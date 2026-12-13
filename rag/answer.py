"""Answer a law question from the top chunks, with citations (PLAN item 5b).

No network: ``complete_json(system, user) -> dict`` and ``searcher.search(query, k)``
are passed in.
"""

from rag.language import detect_language
from rag.llm import ask_checked

MAX_CHUNK_CHARS = 1800

SYSTEM = (
    "Du svarer på spørsmål om norsk lovgivning, og du bruker bare kildene du får. "
    "Svar bare med JSON: {\"answer\": \"...\", \"sources\": [id, ...], \"not_covered\": true|false}. "
    "Skriv svaret på språket som står i siste linje av meldingen. "
    "Gi hovedregelen først, med vilkårene for den (for eksempel krav om skriftlig avtale). "
    "Gjelder en kilde bare en sektor eller gruppe (for eksempel skip, husarbeid eller en bestemt næring), "
    "si det tydelig eller la den ligge. Aldri presenter den som hovedregelen. "
    "Et vilkår eller unntak gjelder bare det leddet det står i, med mindre leddet selv viser til et annet ledd. "
    "Ikke flytt et unntak fra ett ledd over til et annet. "
    "Bruk bare kilder som selv sier det svaret ditt sier. "
    "I \"sources\" tar du bare med id-ene til kildene (høyst to eller tre) som svaret ditt faktisk bygger på, "
    "skrevet nøyaktig som foran hver kilde, men uten hakeparentesene. "
    "Kildene er norsk lov. Spør spørsmålet om et annet lands regler, eller om forholdene i én bestemt bedrift, "
    "dekker kildene det ikke. "
    "Hvis kildene ikke inneholder svaret, sett not_covered til true, la sources være tom, "
    "og si i answer at kildene ikke dekker spørsmålet. Ikke gjett og ikke bruk kunnskap utenfor kildene."
)

REWRITE_SYSTEM = (
    "Du hjelper et søk i norske lover. Skriv om spørsmålet som en kort søkesetning på bokmål, "
    "med norske lovbegreper (for eksempel arbeidstaker, arbeidsgiver, oppsigelse, verneombud). "
    "Svar bare med JSON: {\"query\": \"...\"}."
)

LANGUAGE_LINES = {
    "nb": "Skriv svaret på bokmål.",
    "nn": "Skriv svaret på nynorsk.",
    "en": "Write the answer in English.",
}
RRF_K = 60
SEARCH_DEPTH = 50
# Core laws (VISION 2026-12-12): arbeidsmiljøloven and internkontrollforskriften.
CORE_DOCS = ("LOV-2005-06-17-62", "FOR-1996-12-06-1127")
CORE_SLOTS = 3


def prefer_core(hits, k, slots=CORE_SLOTS, core_docs=CORE_DOCS):
    """Top k of ranked [(id, score)], with up to ``slots`` places kept for the best core-law chunks.

    Order stays the search order, so a core chunk only moves up, never past a better one.
    """
    is_core = lambda i: i.split("/")[0] in core_docs
    keep = {i for i, _ in [h for h in hits if is_core(h[0])][:slots]}
    for i, _ in hits:
        if len(keep) >= k:
            break
        keep.add(i)
    return [h for h in hits if h[0] in keep][:k]


def core_first(sources, core_docs=CORE_DOCS):
    """(sources, see_also): when a core law is cited, other laws move to see_also (VISION 2026-12-13)."""
    core = [s for s in sources if s.split("/")[0] in core_docs]
    if not core:
        return sources, []
    return core, [s for s in sources if s not in core]


def citation_line(chunk):
    part = f" (del {chunk['part']})" if chunk.get("part") else ""
    return f"{chunk.get('short_title') or chunk.get('doc_title', '')} {chunk.get('paragraph', '')}{part}".strip()


def build_prompt(question, shown, language=None):
    """shown: list of chunk dicts. The last line names the language of the answer."""
    parts = "\n\n".join(f"[{c['id']}] {citation_line(c)}\n{c['text'][:MAX_CHUNK_CHARS]}" for c in shown)
    language = language or detect_language(question)
    return f"Spørsmål: {question}\n\nKilder:\n{parts}\n\n{LANGUAGE_LINES[language]}"


def _check_rewrite(reply):
    q = reply.get("query")
    if not isinstance(q, str) or not q.strip():
        return "query is not a non-empty string"
    return None


def rewrite_query(question, complete_json):
    """Bokmål search query for a nynorsk or English question, or None if the model fails."""
    reply, _ = ask_checked(complete_json, REWRITE_SYSTEM, f"Spørsmål: {question}", _check_rewrite)
    return reply["query"].strip() if reply else None


def fuse(rankings, k, rrf_k=RRF_K):
    """Reciprocal rank fusion of several [(id, score)] lists; returns the top k as [(id, score)]."""
    fused = {}
    for hits in rankings:
        for rank, (i, _) in enumerate(hits, start=1):
            fused[i] = fused.get(i, 0.0) + 1.0 / (rrf_k + rank)
    return sorted(fused.items(), key=lambda t: -t[1])[:k]


def _check(reply):
    if not isinstance(reply.get("answer"), str):
        return "answer is not a string"
    if not isinstance(reply.get("sources", []), list):
        return "sources is not a list"
    if not isinstance(reply.get("not_covered", False), bool):
        return "not_covered is not true/false"
    return None


def answer_question(question, searcher, chunks_by_id, complete_json, k=8, rewrite=True, core=True):
    """``rewrite``: for nynorsk and English questions, also search a Bokmål rewrite and fuse.
    ``core``: keep CORE_SLOTS of the k places for the core laws (``prefer_core``), and when a core law
    is cited, move other cited laws to ``see_also`` (``core_first``)."""
    language = detect_language(question)
    search_query = None
    if rewrite and language != "nb":
        search_query = rewrite_query(question, complete_json)
    if search_query:
        hits = fuse([searcher.search(question, SEARCH_DEPTH), searcher.search(search_query, SEARCH_DEPTH)], SEARCH_DEPTH)
    else:
        hits = searcher.search(question, SEARCH_DEPTH)
    hits = prefer_core(hits, k) if core else hits[:k]
    shown = [chunks_by_id[i] for i, _ in hits if i in chunks_by_id]
    shown_ids = [c["id"] for c in shown]
    base = {"question": question, "language": language, "search_query": search_query, "shown": shown_ids}
    reply, error = ask_checked(complete_json, SYSTEM, build_prompt(question, shown, language), _check)
    if reply is None:
        return {**base, "status": "error", "answer": "", "sources": [], "citations": [], "see_also": [],
                "not_covered": False, "dropped": [], "error": error}
    given = [str(s).strip().strip("[]").strip() for s in reply.get("sources", [])]
    sources = []
    for s in given:
        if s in shown_ids and s not in sources:
            sources.append(s)
    dropped = [s for s in given if s not in shown_ids]
    not_covered = bool(reply.get("not_covered", False)) or not sources
    if not_covered:
        sources = []
    sources, see_also = core_first(sources) if core else (sources, [])

    def cite(s):
        return {"id": s, "citation": citation_line(chunks_by_id[s]), "url": chunks_by_id[s].get("url", "")}

    return {**base, "status": "ok", "answer": reply["answer"], "sources": sources,
            "citations": [cite(s) for s in sources], "see_also": [cite(s) for s in see_also],
            "not_covered": not_covered, "dropped": dropped}
