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


GAP_LABELS = ("covered", "partial", "missing", "error")


def _is_gap(status):
    return status in ("partial", "missing")


def gap_scores(report, sheet):
    """Score a gap report against an answer sheet (applicable requirements only).

    accuracy: share of applicable requirements with the right status (error is wrong).
    confusion[gold][predicted]: counts. Gap = partial or missing: recall = gold gaps found,
    precision = predicted gaps that are gold gaps. Passages: for requirements that are
    covered/partial on the sheet, cited ids against the sheet's ids (a finding with no
    citation counts as citing nothing).
    """
    by_key = {f["req_id"]: f for f in report["findings"]}
    key_to_id = {(f["chunk_id"], f["point"]): f["req_id"] for f in report["findings"]}
    confusion = {g: {p: 0 for p in GAP_LABELS} for g in ("covered", "partial", "missing")}
    right = n = 0
    gap_gold = gap_pred = gap_both = 0
    cited = cited_ok = gold_total = 0
    for item in sheet["requirements"]:
        if item["status"] == "not_applicable":
            continue
        f = by_key[key_to_id[(item["chunk_id"], item["point"])]]
        n += 1
        confusion[item["status"]][f["status"]] += 1
        right += f["status"] == item["status"]
        g, p = _is_gap(item["status"]), _is_gap(f["status"])
        gap_gold += g
        gap_pred += p
        gap_both += g and p
        if item["status"] in ("covered", "partial"):
            gold = set(item["passages"])
            got = {x["id"] for x in f["passages"]}
            gold_total += len(gold)
            cited += len(got)
            cited_ok += len(got & gold)
    return {
        "n": n, "accuracy": right / n if n else 0.0, "confusion": confusion,
        "gap_recall": gap_both / gap_gold if gap_gold else 0.0,
        "gap_precision": gap_both / gap_pred if gap_pred else 0.0,
        "gaps_gold": gap_gold, "gaps_predicted": gap_pred,
        "passage_precision": cited_ok / cited if cited else 0.0,
        "passage_recall": cited_ok / gold_total if gold_total else 0.0,
        "errors": sum(1 for f in report["findings"] if f["status"] == "error"),
    }


def answer_scores(results, questions):
    """results: answer_question outputs in the order of ``questions`` (dicts with 'kind', 'relevant_ids').

    not_covered precision/recall over the question kind 'not_covered'; citation hit =
    answerable questions answered with a cited id (part suffix removed) in relevant_ids;
    citation precision = cited ids that are relevant, over all cited ids on answerable questions.
    """
    tp = fp = fn = 0
    hit = answerable = cited = cited_ok = errors = 0
    for res, q in zip(results, questions):
        errors += res["status"] == "error"
        truth = q["kind"] == "not_covered"
        said = res["not_covered"] and res["status"] != "error"
        tp += truth and said
        fp += said and not truth
        fn += truth and not said
        if truth:
            continue
        answerable += 1
        relevant = set(q["relevant_ids"])
        ids = [base_id(s) for s in res["sources"]]
        ok = [i for i in ids if i in relevant]
        hit += bool(ok)
        cited += len(ids)
        cited_ok += len(ok)
    return {
        "n": len(questions), "answerable": answerable,
        "not_covered_precision": tp / (tp + fp) if tp + fp else 0.0,
        "not_covered_recall": tp / (tp + fn) if tp + fn else 0.0,
        "citation_hit": hit / answerable if answerable else 0.0,
        "citation_precision": cited_ok / cited if cited else 0.0,
        "errors": errors,
    }
