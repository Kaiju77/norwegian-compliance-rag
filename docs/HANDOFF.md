# Handoff

## Where things stand

- 2026-12-06: PLAN item 1 is done. `python scripts/build_chunks.py` turns Lovdata's free archives into `data/chunks.jsonl`, with 91,570 citable paragraph pieces carrying id, law, chapter, §, language, dates and URL. 16 tests pass.

## Next

- PLAN item 2: design the test sets, meaning about 100 questions with the right paragraphs, and 2–3 synthetic HMS handbooks with answer sheets. Ask Kai which laws are in scope first (VISION "Still open").

## Known loose ends

- Some single ledd are very long (up to 11,849 words). Split them before embedding (item 4).
- The `del/`, `ins/` and `stv/` folders in the regulation archive are skipped.
- The choice of language model is still open and must be asked before item 5.

## Practical notes

- Windows. The machine has Python 3.14; the code targets 3.12+ and uses only the standard library.
- The Git Bash terminal shows æøå and § as `?`. The data is fine; use `PYTHONIOENCODING=utf-8` or `ascii()` when inspecting it.
- Raw data goes in `data/raw/`, which is git-ignored.
