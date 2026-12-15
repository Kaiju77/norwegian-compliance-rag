# Test sets

Hand-made, fixed test data that every later step (search, gap check, answering) is scored against. It was written before any retrieval existed, so it is not tuned to it. Do not edit it to make a score go up. It is not rebuilt from anything, so it lives in git.

**Scope:** arbeidsmiljøloven (`LOV-2005-06-17-62`) and internkontrollforskriften (`FOR-1996-12-06-1127`). Search runs over all 91,570 chunks in `data/chunks.jsonl`, so hits from other laws count as misses.

## Files

- `questions.jsonl`: 100 questions, one per line. Fields: `id`, `question`, `language` (nb/nn/en), `kind` (lookup, plain, multi, not_covered), `relevant_ids` (chunk ids, most important first; empty for not_covered), `answer` (short reference answer citing the §), `split` (dev or test). The 30 `test` questions are only for the final published scores and must never be looked at while tuning.
- `handbooks/A.md`, `B.md`, `C.md`: three made-up company handbooks. `handbooks/<id>.answers.json` is the answer sheet for each: for 29 requirements (the same list on every sheet, defined in `rag/testsets.py`), the status (covered, partial, missing, not_applicable), the handbook passages that support it, and a one-line note.

- `rules/iso-standin.md` (dev) and `rules/tariff-standin.md` (test): two invented rule documents standing in for a licensed ISO standard and a tariff agreement (PLAN item 10). `rules/<doc>.requirements.json` is the hand list of requirements in each, in the `requirements/hms.json` format: `chunk_id` `rule:<doc>/<number>` (spaces removed, so `§ 3` → `rule:tariff-standin/§3`), `point` the clause number as written, `law_text` verbatim quotes from the clause. A clause may hold several requirements; clauses with none (scope, definitions, notes, annexes) are traps. Tune on the ISO stand-in only.
- `handbooks/D.md`: an invented personnel handbook checked against both rule documents, not the law. `D.answers.json` names them under `sources` and keys each status by the hand list's `id` (`iso-01`…, `tar-01`…).

- Personvern (PLAN item 11): `questions-personvern.jsonl` (q101–q130, 20 dev / 10 test) and handbooks `E.md` (dev) and `F.md` (test, held out) with answer sheets that carry `"framework": "personvern"` and are keyed by `PERSONVERN_KEYS` (the 28 entries of `requirements/personvern.json`). Sheets also carry the company flags `uses_cameras`, `public_body` and `third_country`. Tune on E and the dev questions only.

## The companies are invented

All three companies and their handbooks are made up for testing. Every handbook starts with "SYNTETISK EKSEMPEL" and every company name contains "Eksempel". They are not real firms and nothing in them describes a real business.

| Id | Company | Staff | Language | Character |
|---|---|---|---|---|
| A | Bygg Eksempel AS (construction) | 120 | Bokmål | Thorough, with a few partial points such as a risk assessment without an action plan |
| B | Kafé Eksempel AS (café, catering) | 12 | Bokmål | Thin, many points missing |
| C | Havbruk Eksempel AS (fish farming) | 45 | Nynorsk | Mixed |
| D | Butikk Eksempel AS (sports shop chain) | 60 | Bokmål | Personnel handbook for the rule documents: 24 covered, 7 partial, 10 missing |
| E | Konsulent Eksempel AS (IT services) | 80 | Bokmål | Privacy part of a personnel handbook, mixed: cameras, US cloud backup; 16 covered, 6 partial, 5 missing |
| F | Rekneskap Eksempel AS (accounting office) | 25 | Nynorsk | Thin personnel handbook, no cameras: 4 covered, 6 partial, 14 missing |

## How it was made

1. The questions' `relevant_ids` and reference answers were written by reading the actual chunk text of the two laws in `data/chunks.jsonl`, not from memory.
2. Each handbook was written first. The answer sheet was then filled in by checking each requirement against the handbook text and the law. Every `partial` has a concrete note.
3. `not_covered` questions are about company facts, statistics, foreign law or opinions, so no Norwegian law answers them.

## Checking

`python scripts/check_testsets.py` validates everything against `data/chunks.jsonl` (known chunk ids, no duplicates, valid kinds and statuses, passage ids that exist in the handbooks) and prints counts. It exits non-zero on any error.
