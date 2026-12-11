# Handoff

## Where things stand

- 2026-12-11: PLAN item 4b code is built (76 tests pass): nb-sbert, bge-m3 and hybrid (RRF) methods, approved by Kai. The full embedding builds were started in the Terminal tab "embedding build": nb-sbert (~4.3 h), then bge-m3 (~15.6 h, 510-token windows). Both can resume: if stopped, re-run `python scripts/build_embeddings.py --model <name>`. Output goes to `data/emb_nb_sbert/` and `data/emb_bge_m3/`.
- 2026-12-11: PLAN item 4a is done: BM25 keyword search and the scoring harness. `python scripts/build_bm25.py` then `python scripts/evaluate_retrieval.py --method bm25`; scores in `docs/RESULTS.md` (nb works, nn and en near zero). 67 tests pass. Awaiting the TESTING-NOTES read-through.
- 2026-12-11: PLAN item 3 is done. `requirements/hms.json` holds the 29 HMS requirements (verbatim `law_text`, citation, requirement sentence, evidence, `applies_when` for aml § 3-2 (3) and § 7-1). `python scripts/check_requirements.py` reports 0 errors. 55 tests pass. Awaiting the TESTING-NOTES read-through.
- 2026-12-11: PLAN item 2 is done. `testsets/` holds 100 questions (60 nb, 20 nn, 20 en; 15 not covered; 30 held out as `test`) and three synthetic handbooks (A, B, C) with answer sheets over 29 requirement keys. `python scripts/check_testsets.py` reports 0 errors. 41 tests pass. Reviewed by sampling 15 questions and the whole of sheet B against the law text.
- 2026-12-06: PLAN item 1 is done. `python scripts/build_chunks.py` turns Lovdata's free archives into `data/chunks.jsonl`, with 91,570 citable paragraph pieces carrying id, law, chapter, §, language, dates and URL. 16 tests pass.

## Next

- When both builds are finished, run `python scripts/evaluate_retrieval.py --method X` for nb-sbert, bge-m3, hybrid-nb-sbert and hybrid-bge-m3. Use `--tune` on dev only to pick the hybrid weight, then add the rows to `docs/RESULTS.md` and choose the method for item 5 from the dev scores. Add a TESTING-NOTES line, and that closes item 4.
- Then run the Codex tester over all unchecked TESTING-NOTES lines. Not before the builds finish: line 1 rebuilds `data/chunks.jsonl`, which the builds are reading.
- If bge-m3 turns out too slow on this machine, there are fallbacks: shorter windows, or nb-sbert only. See the PLAN item 4b note.

## Known loose ends

- Some single ledd are very long (up to 11,849 words). Split them before embedding (item 4).
- The `del/`, `ins/` and `stv/` folders in the regulation archive are skipped.
- The choice of language model is still open and must be asked before item 5.

## Practical notes

- Windows. The machine has Python 3.14; the code targets 3.12+ and uses only the standard library.
- The Git Bash terminal shows æøå and § as `?`. The data is fine; use `PYTHONIOENCODING=utf-8` or `ascii()` when inspecting it.
- Raw data goes in `data/raw/`, which is git-ignored.
