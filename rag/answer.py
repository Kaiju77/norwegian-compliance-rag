"""Answer a law question from the top chunks, with citations (PLAN item 5b).

No network: ``complete_json(system, user) -> dict`` and ``searcher.search(query, k)``
are passed in.
"""

from difflib import SequenceMatcher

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
CHECK_SYSTEM = (
    "Du ser etter én bestemt feil i et svar om norsk lov: at svaret knytter et unntak eller vilkår "
    "fra ett ledd til en regel i et annet ledd. Lovteksten er delt i ledd, merket (1), (2) osv. "
    "Eksempel på feilen: første ledd sier 'hvis ikke annet er skriftlig avtalt, gjelder en frist på én måned', "
    "andre ledd sier 'minst tre måneder'. Et svar som sier at de tre månedene gjelder 'med mindre annet er avtalt', "
    "har feilen, for unntaket står i første ledd og gjelder bare én måned. "
    "Se bare etter denne feilen. Manglende opplysninger, ordvalg, paragrafnumre og andre feil skal du ikke rette. "
    "Er du ikke sikker, er svaret ok. "
    "Har svaret ikke feilen, sett ok til true og la answer være tom. "
    "Har det feilen, sett ok til false, si i problem hvilket unntak som står i hvilket ledd, og skriv i answer "
    "svaret på nytt med bare den feilen strøket. Du kan bare stryke ord, ikke legge til eller endre noe. "
    "Svar bare med JSON: {\"ok\": true|false, \"problem\": \"...\", \"answer\": \"...\"}."
)

RRF_K = 60
SEARCH_DEPTH = 50
CORE_DOCS = {
    "hms": {"LOV-2005-06-17-62", "FOR-1996-12-06-1127"},
    "personvern": {"LOV-2018-06-15-38", "FOR-2018-07-02-1107", "FOR-2018-07-02-1108",
                   "LOV-2005-06-17-62/§9-*"},
}
ALL_CORE = frozenset().union(*CORE_DOCS.values())
CORE_SLOTS = 3


def is_core(chunk_id, core_docs=ALL_CORE):
    return chunk_id.partition("/")[0] in core_docs or any(
        pattern.endswith("*") and chunk_id.startswith(pattern[:-1]) for pattern in core_docs
    )


def prefer_core(hits, k, slots=CORE_SLOTS, core_docs=ALL_CORE):
    """Top k of ranked [(id, score)], with up to ``slots`` places kept for the best core-law chunks.

    Order stays the search order, so a core chunk only moves up, never past a better one.
    """
    keep = {i for i, _ in [h for h in hits if is_core(h[0], core_docs)][:slots]}
    for i, _ in hits:
        if len(keep) >= k:
            break
        keep.add(i)
    return [h for h in hits if h[0] in keep][:k]


def core_first(sources, core_docs=ALL_CORE):
    """(sources, see_also): when a core law is cited, other laws move to see_also (VISION 2026-12-13)."""
    core = [s for s in sources if is_core(s, core_docs)]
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


def _check_check(reply):
    if not isinstance(reply.get("ok"), bool):
        return "ok is not true/false"
    if reply["ok"] is False and not (isinstance(reply.get("answer"), str) and reply["answer"].strip()):
        return "ok is false but answer is empty"
    return None


def only_deletes(old, new):
    """True when ``new`` is ``old`` with some words removed and nothing added or changed
    (punctuation at the end of a word may change, so a cut sentence can still end with a full stop)."""
    def words(text):
        return [w.rstrip(".,;:") for w in text.split()]
    ops = SequenceMatcher(None, words(old), words(new), autojunk=False).get_opcodes()
    return all(tag in ("equal", "delete") for tag, *_ in ops)


def check_answer(question, answer, cited, language, complete_json):
    """Ledd check (PLAN item 9). cited: chunk dicts the answer cites.
    Returns (answer, check) where check = {"changed": bool, "problem": str}; the answer is kept
    when the check fails or its rewrite adds or changes words (it may only delete)."""
    parts = "\n\n".join(f"{citation_line(c)}\n{c['text'][:MAX_CHUNK_CHARS]}" for c in cited)
    user = f"Spørsmål: {question}\n\nLovtekst:\n{parts}\n\nSvar: {answer}\n\n{LANGUAGE_LINES[language]}"
    reply, error = ask_checked(complete_json, CHECK_SYSTEM, user, _check_check)
    if reply is None:
        return answer, {"changed": False, "problem": "", "error": error}
    problem = str(reply.get("problem", "") or "")
    if reply["ok"]:
        return answer, {"changed": False, "problem": ""}
    fixed = reply["answer"].strip()
    if fixed.split() == answer.split():
        return answer, {"changed": False, "problem": problem}
    if not only_deletes(answer, fixed):
        return answer, {"changed": False, "problem": problem, "error": "rewrite adds or changes words"}
    return fixed, {"changed": True, "problem": problem}


def answer_question(question, searcher, chunks_by_id, complete_json, k=8, rewrite=True, core=True, check=True):
    """``rewrite``: for nynorsk and English questions, also search a Bokmål rewrite and fuse.
    ``core``: keep CORE_SLOTS of the k places for the core laws (``prefer_core``), and when a core law
    is cited, move other cited laws to ``see_also`` (``core_first``).
    ``check``: run the ledd check (``check_answer``) on answers that cite something."""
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

    text = reply["answer"]
    extra = {}
    if check and sources:
        text, extra["check"] = check_answer(question, text, [chunks_by_id[s] for s in sources + see_also],
                                            language, complete_json)
    return {**base, "status": "ok", "answer": text, "sources": sources,
            "citations": [cite(s) for s in sources], "see_also": [cite(s) for s in see_also],
            "not_covered": not_covered, "dropped": dropped, **extra}
