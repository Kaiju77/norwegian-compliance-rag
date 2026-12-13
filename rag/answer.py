"""Answer a law question from the top chunks, with citations (PLAN item 5b).

No network: ``complete_json(system, user) -> dict`` and ``searcher.search(query, k)``
are passed in.
"""

import re

from rag.language import detect_language
from rag.llm import ask_checked

MAX_CHUNK_CHARS = 1800

SYSTEM = (
    "Du svarer på spørsmål om norsk lovgivning, og du bruker bare kildene du får. "
    "Svar bare med JSON: {\"answer\": \"...\", \"claims\": [{\"source\": id, \"ledd\": nummer eller null, "
    "\"quote\": \"...\"}], \"not_covered\": true|false}. "
    "Skriv svaret på språket som står i siste linje av meldingen. "
    "Gi hovedregelen først, med vilkårene for den (for eksempel krav om skriftlig avtale). "
    "Gjelder en kilde bare en sektor eller gruppe (for eksempel skip, husarbeid eller en bestemt næring), "
    "bruk den bare når spørsmålet gjelder den sektoren eller gruppen. Aldri presenter den som hovedregelen. "
    "Et vilkår eller unntak gjelder bare det leddet det står i, med mindre leddet selv viser til et annet ledd. "
    "Ikke flytt et unntak fra ett ledd over til et annet. "
    "I \"claims\" gir du for hvert viktig punkt i svaret: id-en til kilden (skrevet nøyaktig som foran kilden, "
    "uten hakeparentesene), nummeret på leddet, altså tallet i parentes foran leddet (null hvis kilden ikke har "
    "ledd), og et ordrett sitat fra det leddet, fra fire ord til én setning, som sier det svaret ditt sier. "
    "Sitatet skal være på norsk, kopiert nøyaktig fra kilden, uansett hvilket språk svaret er på. "
    "Bruk høyst tre kilder, og bare kilder som selv sier det svaret ditt sier. "
    "Kildene er norsk lov. Spør spørsmålet om et annet lands regler, eller om forholdene i én bestemt bedrift, "
    "dekker kildene det ikke. "
    "Hvis kildene ikke inneholder svaret, sett not_covered til true, la claims være tom, "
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


def citation_line(chunk):
    part = f" (del {chunk['part']})" if chunk.get("part") else ""
    return f"{chunk.get('short_title') or chunk.get('doc_title', '')} {chunk.get('paragraph', '')}{part}".strip()


MAX_SOURCES = 3
MIN_QUOTE_WORDS = 3
ORDINALS = ("første", "andre", "tredje", "fjerde", "femte", "sjette", "sjuende", "åttende", "niende",
            "tiende", "ellevte", "tolvte")
LEDD_START = re.compile(r"(?m)^\((\d+)\)\s")
QUOTE_CHARS = str.maketrans({"«": '"', "»": '"', "“": '"', "”": '"', "„": '"', "’": "'", "‘": "'",
                             "–": "-", "—": "-", "\u00a0": " "})


def _norm(text):
    return " ".join(text.translate(QUOTE_CHARS).lower().split())


def split_ledd(text):
    """{ledd number: text} from the "(n) " markers at line starts; {None: text} when there are none."""
    marks = list(LEDD_START.finditer(text))
    if not marks:
        return {None: text}
    parts = {}
    if marks[0].start() > 0:  # a split paragraph can start inside a ledd
        parts[None] = text[:marks[0].start()]
    for m, nxt in zip(marks, marks[1:] + [None]):
        parts[int(m.group(1))] = text[m.start():nxt.start() if nxt else len(text)]
    return parts


def find_quote(chunk_text, quote):
    """Ledd number (or None) where the quote stands verbatim, False if it is not in the chunk.

    The quote may be cut with "..." or "…"; every piece must stand in the same ledd, in order.
    """
    pieces = [_norm(p).strip(" .,;:\"'") for p in re.split(r"\.\.\.|…", quote)]
    pieces = [p for p in pieces if p]
    if not pieces or sum(len(p.split()) for p in pieces) < MIN_QUOTE_WORDS:
        return False
    for number, text in split_ledd(chunk_text).items():
        hay, at = _norm(text), 0
        for piece in pieces:
            at = hay.find(piece, at)
            if at < 0:
                break
            at += len(piece)
        else:
            return number
    return False


def ledd_words(numbers):
    """[2] -> "andre ledd", [1, 3] -> "første og tredje ledd"."""
    words = [ORDINALS[n - 1] if 0 < n <= len(ORDINALS) else f"({n})" for n in sorted(set(numbers))]
    if not words:
        return ""
    return (", ".join(words[:-1]) + " og " + words[-1] if len(words) > 1 else words[0]) + " ledd"


def check_claims(claims, shown_by_id):
    """Verify the model's claims. Returns (sources in order, {source: [ledd]}, dropped claims)."""
    sources, ledd, dropped = [], {}, []
    for claim in claims:
        if not isinstance(claim, dict):
            dropped.append({"claim": claim, "why": "not an object"})
            continue
        source = str(claim.get("source", "")).strip().strip("[]").strip()
        quote = claim.get("quote")
        if source not in shown_by_id:
            dropped.append({**claim, "why": "source not shown"})
            continue
        if not isinstance(quote, str):
            dropped.append({**claim, "why": "no quote"})
            continue
        found = find_quote(shown_by_id[source]["text"], quote)
        if found is False:
            dropped.append({**claim, "why": "quote not in source"})
            continue
        if source not in sources:
            if len(sources) >= MAX_SOURCES:
                dropped.append({**claim, "why": "more than %d sources" % MAX_SOURCES})
                continue
            sources.append(source)
            ledd[source] = []
        if found is not None and found not in ledd[source]:
            ledd[source].append(found)
    return sources, ledd, dropped


def citation_with_ledd(chunk, numbers):
    words = ledd_words(numbers or [])
    return f"{citation_line(chunk)} {words}" if words else citation_line(chunk)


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
    if not isinstance(reply.get("claims", []), list):
        return "claims is not a list"
    if not isinstance(reply.get("not_covered", False), bool):
        return "not_covered is not true/false"
    return None


RETRY_NOTE = ("\n\nDitt forrige svar hadde ingen sitat som sto ordrett i kilden det viste til. "
              "Kopier sitatene nøyaktig fra kildeteksten, på norsk, og oppgi riktig ledd.")


def answer_question(question, searcher, chunks_by_id, complete_json, k=8, rewrite=True, core=True):
    """``rewrite``: for nynorsk and English questions, also search a Bokmål rewrite and fuse.
    ``core``: keep CORE_SLOTS of the k places for the core laws (``prefer_core``)."""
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
    prompt = build_prompt(question, shown, language)
    reply, error = ask_checked(complete_json, SYSTEM, prompt, _check)
    if reply is None:
        return {**base, "status": "error", "answer": "", "sources": [], "not_covered": False,
                "dropped": [], "dropped_claims": [], "error": error}
    shown_by_id = {c["id"]: c for c in shown}
    claims = reply.get("claims", [])
    sources, ledd, dropped_claims = check_claims(claims, shown_by_id)
    retried = unverified = False
    if not sources and claims and not reply.get("not_covered", False):
        retried = True
        second, _ = ask_checked(complete_json, SYSTEM, prompt + RETRY_NOTE, _check)
        if second is not None:
            sources2, ledd2, dropped2 = check_claims(second.get("claims", []), shown_by_id)
            if sources2 or second.get("not_covered", False):
                reply, claims, sources, ledd, dropped_claims = second, second.get("claims", []), sources2, ledd2, dropped2
        if not sources and not reply.get("not_covered", False):
            # Old behaviour, flagged: the model's shown sources without a verified quote.
            for c in claims:
                sid = str(c.get("source", "")).strip().strip("[]").strip() if isinstance(c, dict) else ""
                if sid in shown_by_id and sid not in sources and len(sources) < MAX_SOURCES:
                    sources.append(sid)
                    ledd[sid] = []
            unverified = bool(sources)
    given = [str(c.get("source", "")).strip().strip("[]").strip() for c in claims if isinstance(c, dict)]
    dropped = [s for s in dict.fromkeys(given) if s not in shown_ids]
    not_covered = bool(reply.get("not_covered", False)) or not sources
    if not_covered:
        sources = []
    return {**base, "status": "ok", "answer": reply["answer"], "sources": sources,
            "citations": [{"id": s, "citation": citation_with_ledd(chunks_by_id[s], ledd.get(s)),
                           "ledd": sorted(ledd.get(s, [])), "url": chunks_by_id[s].get("url", "")}
                          for s in sources],
            "not_covered": not_covered, "dropped": dropped, "dropped_claims": dropped_claims,
            "retried": retried, "unverified": unverified}
