# Test sets

Hand-made, fixed test data that every later step (search, gap check, answering) is scored against. It was written before any retrieval existed, so it is not tuned to it. Do not edit it to make a score go up. It is not rebuilt from anything, so it lives in git.

**Scope:** arbeidsmiljøloven (`LOV-2005-06-17-62`) and internkontrollforskriften (`FOR-1996-12-06-1127`). Search runs over all 91,570 chunks in `data/chunks.jsonl`, so hits from other laws count as misses.

## Files

- `questions.jsonl`: 100 questions, one per line. Fields: `id`, `question`, `language` (nb/nn/en), `kind` (lookup, plain, multi, not_covered), `relevant_ids` (chunk ids, most important first; empty for not_covered), `answer` (short reference answer citing the §), `split` (dev or test). The 30 `test` questions are only for the final published scores and must never be looked at while tuning.
- `handbooks/A.md`, `B.md`, `C.md`: three made-up company handbooks. `handbooks/<id>.answers.json` is the answer sheet for each: for 29 requirements (the same list on every sheet, defined in `rag/testsets.py`), the status (covered, partial, missing, not_applicable), the handbook passages that support it, and a one-line note.

## The companies are invented

All three companies and their handbooks are made up for testing. Every handbook starts with "SYNTETISK EKSEMPEL" and every company name contains "Eksempel". They are not real firms and nothing in them describes a real business.

| Id | Company | Staff | Language | Character |
|---|---|---|---|---|
| A | Bygg Eksempel AS (construction) | 120 | Bokmål | Thorough, with a few partial points such as a risk assessment without an action plan |
| B | Kafé Eksempel AS (café, catering) | 12 | Bokmål | Thin, many points missing |
| C | Havbruk Eksempel AS (fish farming) | 45 | Nynorsk | Mixed |

## How it was made

1. The questions' `relevant_ids` and reference answers were written by reading the actual chunk text of the two laws in `data/chunks.jsonl`, not from memory.
2. Each handbook was written first. The answer sheet was then filled in by checking each requirement against the handbook text and the law. Every `partial` has a concrete note.
3. `not_covered` questions are about company facts, statistics, foreign law or opinions, so no Norwegian law answers them.

## Checking

`python scripts/check_testsets.py` validates everything against `data/chunks.jsonl` (known chunk ids, no duplicates, valid kinds and statuses, passage ids that exist in the handbooks) and prints counts. It exits non-zero on any error.
