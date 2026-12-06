# Testing notes

How to test: follow the run instructions in `CLAUDE.md`. For each unchecked `- [ ]` line below, do every check it describes. Write what you found, indented under the line, then tick the line (`- [x]`). Leave a line unticked if any check failed, and say which one.

- [ ] Chunk build: run `python scripts/build_chunks.py`. It should finish without errors and report about 91,000 chunks and 0 duplicate ids. In `data/chunks.jsonl`, find `LOV-2005-06-17-62/§10-6`: the title is "Overtid", the ledd (1)–(12) are in order, and the URL opens § 10-6 on lovdata.no. Find `FOR-1996-12-06-1127/§5`: the text holds its numbered list 1–8.
