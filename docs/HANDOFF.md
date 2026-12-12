# Handoff

## Where things stand

- 2026-12-12: PLAN item 4 is done. Embedding builds are complete in `data/emb_nb_sbert/` and `data/emb_bge_m3/` (git-ignored; a rebuild takes about 14 h on CPU). All five methods are scored in `docs/RESULTS.md`. Chosen for item 5: bge-m3 for law search (dev MRR 0.62 against 0.22 for BM25) and hybrid-bge-m3 for handbook passages (every passage within the top 10). 76 tests pass.
- Items 1–3 are done (chunks, test sets, HMS requirement list); details are in PLAN.md.
- 2026-12-12: all TESTING-NOTES lines passed (Codex, with the Lovdata links checked by Claude). Codex runs in a read-only sandbox, so it can't write the notes itself: copy its findings in.

## Next

- PLAN item 5: gap check and answering. Kai must choose the answering language model first (VISION "Still open"). A score cut-off cannot detect "not covered", so the model must judge it.

## Known loose ends

- Some single ledd are very long (up to 11,849 words). Split them before embedding (item 4).
- The `del/`, `ins/` and `stv/` folders in the regulation archive are skipped.
- The choice of language model is still open and must be asked before item 5.

## Practical notes

- Windows. The machine has Python 3.14; the code targets 3.12+ and uses only the standard library.
- The Git Bash terminal shows æøå and § as `?`. The data is fine; use `PYTHONIOENCODING=utf-8` or `ascii()` when inspecting it.
- Raw data goes in `data/raw/`, which is git-ignored.
