# Handoff

## Where things stand

- 2026-12-15: PLAN item 11 (personvern for ansattdata) is designed, and step 1 is built (Claude): 28 requirements, handbooks E (dev) and F (test), 30 questions q101–q130. 152 tests pass, both check scripts 0 errors. Core laws are per framework (VISION 2026-12-15, Claude's recommendation; Kai not yet sure). Next: step 2 (engine, page, per-framework core laws) to Codex Astra 6.3 in a worktree. The Codex allowance ran out on 2026-12-15 and resets 2026-12-19 10:40, so step 2 waits for that unless Kai sends it to the `builder` subagent. The brief is the step 2 list in PLAN item 11 plus: hms prompt text unchanged; personvern role "Du er en nøyaktig personvernrevisor. Du vurderer om utdrag fra en personalhåndbok oppfyller ett lovkrav."; core sets as in the PLAN paragraph, union by default; `--questions PATH` for evaluate_answers.py; export_demo.py exports E, F and q101–q130 beside today's output. Then step 3 (scores, demo) by Claude. Open TESTING-NOTES line: personvern requirement list (no browser, Claude can run it).
- 2026-12-14: all open TESTING-NOTES lines for items 8–10 pass (Claude, no Codex). Rule-list findings now carry the document's title (Kai's choice; rechecked in the browser). Still open: the ledd-check overtime answer adds a road-transport rule from an uncited regulation.
- 2026-12-14: PLAN item 10 is built and merged: upload your own rule documents (.md/.txt/.docx/.pdf) in "Egne regelverk", review and approve the extracted requirements, and check a handbook against them with HMS. 148 tests pass. Extraction recall 0.96 on the ISO stand-in (dev), 0.59 on the tariff stand-in (test, not inspected). Open: the TESTING-NOTES play-through line (browser, real model). Next idea: a second dev document in tariff style to lift tariff recall.
- 2026-12-14: Kai decided that companies upload their own rule documents (ISO, tariff agreements, own rules) and review the extracted requirements before the check (VISION). PLAN item 10 is designed. Next: Claude writes the stand-in documents, hand lists and handbook D (step 1), then Codex Astra 6.3 builds steps 2–6. PDF reading with `pypdf` is approved and installed.
- 2026-12-14: PLAN item 9 is built (Claude): a ledd check after each answer strikes an exception moved from another ledd; it may only delete words. q081 is fixed. Judge agrees: dev 0.633 → 0.667, test 0.760 → 0.800, contradicts unchanged (RESULTS.md). 133 tests pass. Demo re-exported and README updated, pushed (test hit 0.92 / precision 0.758 in the fresh demo answers). Next: the HR/GDPR/ISO proposal; Kai said ISO comes next, and the open questions in PLAN.md (ISO copyright, licensed copy) need his answers first.
- 2026-12-14: PLAN item 8 is built (Claude) and published. Answers cite only the core laws when they cite one; other laws show under "Se også" (VISION 2026-12-13). Citation precision 0.49 → 0.79 on dev, 0.46 → 0.73 on test; test hit 0.92 → 0.88 (q092). The quoted-claims design was tried and dropped. New `--judge` flag in `evaluate_answers.py` (local model compares each answer with the reference). The demo is re-exported and the README updated. Still open: q081 moves an exception between ledd; the ledd rule in the prompt did not fix it. Next idea: a check step against the law text, tuned on dev. The HR/GDPR/ISO proposal in PLAN.md waits for Kai.
- 2026-12-13: PLAN item 7 is built: `site/` holds the static demo (export of 100 questions and handbooks A, B, C), `README.md` the English write-up. 124 tests pass. Fresh test scores: hit 0.920, English 5/5 (RESULTS.md). Not published: `REPO_URL`/`DEMO_URL` placeholders remain, no code licence, no GitHub repo.
- 2026-12-13: PLAN item 6 (local web page) is built and merged: `python scripts/serve.py`, then open the address it prints. Gap report with both sources per finding, example scores, report download, question tab. 118 tests pass. Codex's browser check passed; the TESTING-NOTES play-through line is open.
- 2026-12-13: item 6 built, 118 tests pass. See PLAN item 6 for decisions and the live Chrome check. Run `python scripts/serve.py` in the checkout with the law data and cached model. This worktree has no `data/`.

- 2026-12-12: law search keeps 3 of 8 places for arbeidsmiljøloven and internkontrollforskriften (VISION 2026-12-12). Dev answers: citation hit 0.933, not_covered precision 1.000, language match 1.000 (RESULTS.md). 104 tests pass.
- 2026-12-12: fixes after the item 5 read-through are built (PLAN item 5, "Fixes after testing"); 101 tests pass. Answers are now in the question's language (dev 1.000, was 0.714), keep conditions, and nynorsk/English questions are also searched with a Bokmål rewrite. The gap check prompt is unchanged (stricter rules lowered B); `not_applicable` findings now give a reason.
- 2026-12-12: PLAN item 5 is built and scored with qwen3.5:9b, run locally through Ollama on the Arc B580 GPU (VISION 2026-12-12); 93 tests pass. Gap check: every gap found in A and B, 7 of 9 in held-out C (two gaps judged covered). Answers, test split: not_covered 5/5, citation hit 0.88, citation precision 0.49 (cites extra chunks); English is weakest.
- 2026-12-12: PLAN item 4 is done. Embedding builds are complete in `data/emb_nb_sbert/` and `data/emb_bge_m3/` (git-ignored; a rebuild takes about 14 h on CPU). All five methods are scored in `docs/RESULTS.md`. Chosen for item 5: bge-m3 for law search (dev MRR 0.62 against 0.22 for BM25) and hybrid-bge-m3 for handbook passages (every passage within the top 10). 76 tests pass.
- Items 1–3 are done (chunks, test sets, HMS requirement list); details are in PLAN.md.
- 2026-12-12: all TESTING-NOTES lines passed (Codex, with the Lovdata links checked by Claude). Codex runs in a read-only sandbox, so it can't write the notes itself: copy its findings in.

## Next

- 2026-12-12: all rechecks and the core-law line were run live and pass (TESTING-NOTES). The two older item 5 lines stay unticked; their findings are answered by the rechecks or listed as weaknesses.
- Known weaknesses: nynorsk answers mix in Bokmål forms; moved exceptions are now struck by the ledd check (item 9), but it misses some (three broken replies on test); q059 (a question about one company) still answered; gap hms-09/hms-21 judgments on B.
- 2026-12-13: published. Public repo https://github.com/Kaiju77/norwegian-compliance-rag (MIT; the author email is on every commit), demo https://kaiju77.github.io/norwegian-compliance-rag/ via `.github/workflows/pages.yml` (deploys `site/` on push to master). Live page checked: scores and 100 questions show.

## Known loose ends

- Some single ledd are very long (up to 11,849 words). Split them before embedding (item 4).
- The `del/`, `ins/` and `stv/` folders in the regulation archive are skipped.

## Practical notes

- Windows. The machine has Python 3.14; the code targets 3.12+ and uses only the standard library.
- The Git Bash terminal shows æøå and § as `?`. The data is fine; use `PYTHONIOENCODING=utf-8` or `ascii()` when inspecting it.
- Raw data goes in `data/raw/`, which is git-ignored.
