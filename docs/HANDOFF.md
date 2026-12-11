# Handoff

## Where things stand

- 2026-12-11: PLAN item 2 is done. `testsets/` holds 100 questions (60 nb, 20 nn, 20 en; 15 not covered; 30 held out as `test`) and three synthetic handbooks (A, B, C) with answer sheets over 29 requirement keys. `python scripts/check_testsets.py` reports 0 errors. 41 tests pass. Reviewed by sampling 15 questions and the whole of sheet B against the law text.
- 2026-12-06: PLAN item 1 is done. `python scripts/build_chunks.py` turns Lovdata's free archives into `data/chunks.jsonl`, with 91,570 citable paragraph pieces carrying id, law, chapter, §, language, dates and URL. 16 tests pass.

## Next

- The tester spot-checks `testsets/` (TESTING-NOTES line).
- PLAN item 3: design the requirement list. Start from the 29 (chunk id, point) keys in `rag/testsets.py` (`REQUIRED_KEYS`).

## Known loose ends

- Some single ledd are very long (up to 11,849 words). Split them before embedding (item 4).
- The `del/`, `ins/` and `stv/` folders in the regulation archive are skipped.
- The choice of language model is still open and must be asked before item 5.

## Practical notes

- Windows. The machine has Python 3.14; the code targets 3.12+ and uses only the standard library.
- The Git Bash terminal shows æøå and § as `?`. The data is fine; use `PYTHONIOENCODING=utf-8` or `ascii()` when inspecting it.
- Raw data goes in `data/raw/`, which is git-ignored.
