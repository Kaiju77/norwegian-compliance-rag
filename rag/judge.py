"""Rough correctness check: does an answer agree with the reference answer? (PLAN item 8)

The same local model judges, so the score compares runs; it does not prove correctness.
``complete_json(system, user) -> dict`` is passed in.
"""

from rag.llm import ask_checked

VERDICTS = ("agrees", "partial", "contradicts")

SYSTEM = (
    "Du kontrollerer svar om norsk lov. Du får et spørsmål, en fasit og et svar. "
    "Avgjør om svaret stemmer med fasiten: "
    "\"agrees\" hvis hovedpoenget og tallene stemmer og svaret ikke påstår noe fasiten motsier; "
    "\"partial\" hvis svaret er riktig, men mangler noe vesentlig fra fasiten; "
    "\"contradicts\" hvis svaret sier noe som strider mot fasiten, for eksempel feil tall, feil vilkår "
    "eller et unntak som ikke gjelder. Ekstra riktige opplysninger er ingen feil. "
    "Svaret og fasiten kan være på ulike språk. "
    "Svar bare med JSON: {\"verdict\": \"agrees|partial|contradicts\", \"reason\": \"én kort setning\"}."
)


def _check(reply):
    if reply.get("verdict") not in VERDICTS:
        return "verdict is not agrees/partial/contradicts"
    return None


def judge_answer(question, reference, answer, complete_json):
    reply, error = ask_checked(complete_json, SYSTEM,
                               f"Spørsmål: {question}\n\nFasit: {reference}\n\nSvar: {answer}", _check)
    if reply is None:
        return {"verdict": "error", "reason": error}
    return {"verdict": reply["verdict"], "reason": str(reply.get("reason", ""))}


def judge_scores(judged):
    """Shares of agrees/partial/contradicts among judged answers (errors left out of the shares)."""
    done = [j for j in judged if j["verdict"] in VERDICTS]
    out = {"judged": len(done), "errors": len(judged) - len(done)}
    for v in VERDICTS:
        out[v] = sum(j["verdict"] == v for j in done) / len(done) if done else 0.0
    return out


def judge_results(results, questions, complete_json):
    """Judge every answered result of an answerable question; adds "judge" to those results."""
    by_id = {q["id"]: q for q in questions}
    judged = []
    for r in results:
        q = by_id.get(r["id"])
        if not q or not q["relevant_ids"] or r["status"] != "ok" or r["not_covered"]:
            continue
        r["judge"] = judge_answer(q["question"], q["answer"], r["answer"], complete_json)
        judged.append(r["judge"])
    return judge_scores(judged)
