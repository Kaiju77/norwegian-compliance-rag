"""Scoring of retrievers: hit@k and MRR, plus the two test-set runs."""

KS = (1, 5, 10)
MRR_K = 10


def base_id(chunk_id):
    """Drop a part suffix: 'X/§1#2' -> 'X/§1'."""
    return chunk_id.split("#", 1)[0]


def score(ranked_per_query, relevant_per_query, ks=KS):
    """ranked_per_query: list of ranked id lists; relevant_per_query: list of sets.

    Returns {'n', 'hit@k'..., 'mrr@10'}. Queries without relevant ids must be
    left out by the caller.
    """
    n = len(ranked_per_query)
    hits = {k: 0 for k in ks}
    rr = 0.0
    for ranked, relevant in zip(ranked_per_query, relevant_per_query):
        first = None
        for rank, rid in enumerate(ranked, start=1):
            if rid in relevant:
                first = rank
                break
        if first is None:
            continue
        for k in ks:
            if first <= k:
                hits[k] += 1
        if first <= MRR_K:
            rr += 1.0 / first
    result = {"n": n}
    for k in ks:
        result[f"hit@{k}"] = hits[k] / n if n else 0.0
    result["mrr@10"] = rr / n if n else 0.0
    return result


def _dedupe(ids):
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def law_runs(search_fn, questions, k=50):
    """Search each answerable question. Returns (runs, top_scores_not_covered).

    runs: list of dicts with question, ranked (part suffixes removed, repeats
    dropped) and relevant. search_fn(query, k) -> [(id, score)].
    """
    runs, not_covered = [], []
    for q in questions:
        results = search_fn(q["question"], k)
        if q["kind"] == "not_covered":
            not_covered.append({"id": q["id"], "split": q["split"], "language": q["language"],
                                "top_score": results[0][1] if results else 0.0})
            continue
        runs.append({"question": q,
                     "ranked": _dedupe(base_id(i) for i, _ in results),
                     "relevant": set(q["relevant_ids"])})
    return runs, not_covered


def requirement_query(req):
    return " ".join([req["requirement"]] + list(req.get("evidence", [])))


def handbook_runs(search_fn, reqs, sheet, k=10):
    """One run per requirement that has passages on the sheet (covered/partial)."""
    by_key = {(r["chunk_id"], r["point"]): r for r in reqs}
    runs = []
    for item in sheet["requirements"]:
        if item["status"] not in ("covered", "partial"):
            continue
        req = by_key[(item["chunk_id"], item["point"])]
        results = search_fn(requirement_query(req), k)
        runs.append({"requirement": req["id"], "ranked": [i for i, _ in results],
                     "relevant": set(item["passages"])})
    return runs


def summarize(runs):
    return score([r["ranked"] for r in runs], [r["relevant"] for r in runs])
