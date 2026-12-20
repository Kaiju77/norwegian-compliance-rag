# Plan

## Done

- 2026-12-06: Project set up (docs, git).
- 2026-12-06: Item 1, laws split into citable pieces (details under item 1).
- 2026-12-11: Item 2, test sets. Item 3, HMS requirement list.
- 2026-12-12: Item 4, retrieval with scores: bge-m3 for law search, hybrid-bge-m3 for handbook passages (details under item 4, scores in `docs/RESULTS.md`).

## Next

### 1. Load the laws and split them into citable pieces

**Goal:** Turn Lovdata's free dataset of current laws and central regulations into clean pieces of text. Each piece is one paragraph (§), with enough metadata to cite it exactly. Everything later builds on this. It needs no language model and costs nothing.

**Source:** Lovdata's public data (NLOD 2.0 licence): `gjeldende-lover.tar.bz2` and `gjeldende-sentrale-forskrifter.tar.bz2` from `https://api.lovdata.no/v1/publicData/list` / `.../get/<file>`. Check the exact URLs and file format against the live list before writing the parser. The archive holds one XML/HTML file per law or regulation.

**Design:**
- Python 3.12, standard library only. Tests use `unittest`, so adding pytest doesn't need Kai's approval.
- `scripts/download_lovdata.py`: downloads the two archives into `data/raw/` (git-ignored) and skips files that already exist.
- `rag/ingest.py`: reads each document and produces a list of `Chunk` records:
  - `id`: stable, e.g. `LOV-2005-06-17-62/§10-6` (Lovdata ID + paragraph)
  - `doc_id`, `doc_title` (e.g. "Lov om arbeidsmiljø, arbeidstid og stillingsvern mv. (arbeidsmiljøloven)"), `short_title` ("arbeidsmiljøloven")
  - `kind`: `lov` or `forskrift`
  - `chapter` (number and heading), `paragraph` (e.g. `§ 10-6`), `paragraph_title`
  - `text`: the paragraph's full text, with numbered sub-paragraphs (ledd) and lettered items kept in order
  - `language`: `nb` or `nn` (from the document's metadata if present, else a simple word-list guess)
  - `in_force_from`, `last_changed` when the metadata has them
  - `url`: link to the paragraph on lovdata.no
- If a paragraph is longer than about 1,500 words, split it at ledd boundaries. Each part keeps the same citation, plus `part` 1, 2, ...
- Skip repealed paragraphs ("Opphevet"), and count them in the output.
- `scripts/build_chunks.py`: writes all chunks to `data/chunks.jsonl` and prints a short summary (documents, chunks, skipped, languages).

**Format checked against the live data (2026-12-06):**
- URLs are as above. `gjeldende-lover.tar.bz2` (~6 MB) holds `nl/*.xml` (753 laws). `gjeldende-sentrale-forskrifter.tar.bz2` (~22 MB) holds `sf/*.xml` (3,471 regulations) plus `del/`, `ins/`, `stv/`, which we skip for now. Read the files straight from the archives with `tarfile`; there is no need to unpack them.
- Each file is well-formed XHTML, so `xml.etree.ElementTree` parses all 4,224 without errors.
- Metadata sits in `<dd class="...">` under `header.documentHeader`: `legacyID` (`LOV-2005-06-17-62` / `FOR-1996-12-06-1127`, which is the doc_id), `title`, `titleShort` (e.g. "Arbeidsmiljøloven – aml", so the short_title is the part before " – "), `dateInForce`, `lastChangeInForce`, `refid` (`lov/2005-06-17-62`, used for the URL).
- `<html lang>` is `no` in most files, `nb` in 1,366 and `nn` in 121. `nb`/`nn` are trusted; for `no` use the word-list guess.
- Chapters are `<section class="section">` with an `<h2>` heading like "Kapittel 10. Arbeidstid". Sections can nest (part > chapter); use the nearest section that has a heading.
- A paragraph is `<article class="legalArticle" data-name="§10-6">`, and its header holds `span.legalArticleValue` ("§ 10-6") and `span.legalArticleTitle` ("Overtid"). Ledd are `article.legalP` or `article.numberedLegalP`, list items are `ol > li[data-name="a."] > article.listArticle`, and `p.leddfortsettelse` continues a ledd.
- **Tables carry requirements:** internkontrollforskriften § 5 holds its numbered list in a `<table>`. Write each table row as one line, with the cells joined by " | ".
- Drop `article.changesToParent` (the amendment history), footnotes and `sup.footnotereference` from the text.
- A paragraph is repealed when its title is "(Opphevet)".
- Some names repeat in 58 documents (e.g. two `§6-2` in different chapters, which happens in transitional provisions). Ids must be unique: on a repeat, append `@` + the element's `id` attribute (`LOV-1999-12-17-95/§6-2@kapittel-7-paragraf-2`).
- 485 documents have no `legalArticle` (short regulations). Each of them becomes one chunk with id `<doc_id>/dokument`, an empty paragraph, and the body text, using the same long-text split.
- Paragraph URL: `https://lovdata.no/<refid>/<data-name>`, e.g. `https://lovdata.no/lov/2005-06-17-62/§10-6`.

**Tests:** `tests/fixtures/` holds two small hand-cut sample files: one law in Bokmål with chapters, sub-paragraphs and one repealed paragraph, and one regulation in Nynorsk. Cut them from real Lovdata files so that they keep the real markup, and include a table, a lettered list and a repeated paragraph name. The tests check the table rows, the chunk ids, citations, ledd order, the repealed paragraph being skipped, language detection, and the long-paragraph split.

**Done when:** `python -m unittest` passes, and `build_chunks.py` runs on the real archives with the arbeidsmiljøloven chunks looking right by spot-check (§ 10-6 on overtime is present and correctly cited).

**Built 2026-12-06:** `rag/ingest.py`, `scripts/download_lovdata.py`, `scripts/build_chunks.py` and 16 tests on four fixtures cut from real files. The real build reads 4,224 documents with 0 parse errors and gives 91,570 chunks (27,597 lov, 63,973 forskrift; 85,615 nb, 5,955 nn). It skips 3,221 repealed or empty paragraphs, finds 0 duplicate ids and takes about 18 s. Spot-checks pass: aml § 10-6 has 12 ledd in order and the right URL, and internkontrollforskriften § 5 has its 9 table rows. Decisions taken while building:
1. A split paragraph gets the id `<id>#1`, `#2` and so on, with `part` set to the same number. An unsplit paragraph has `part` null.
2. Grunnloven is in both archives under one id (nb and nn), so the second copy gets ids like `LOV-1814-05-17@nn/§1`, while `doc_id` stays the same.
3. For a repeated paragraph name, the first occurrence keeps the plain id and later ones get `@<element id>`.
4. `chapter` is the full heading of the nearest section that has one, and is empty if there is none.
5. `short_title` is the part of `titleShort` before " – ". If it is missing, the full title is used.
6. In documents that have paragraphs, only the paragraph text is kept. Comments, appendices and images outside them are dropped.
7. Empty paragraphs are counted together with repealed ones in a single skipped total.
8. A single ledd longer than the limit stays whole, so the longest chunk is 11,849 words. **Left for item 4:** split these at sentence or line level before embedding.
9. For `lang="no"`, the language is guessed from a small word list, and ties go to Bokmål.

### 2. Test sets

**Goal:** Fixed, hand-checked test sets that every later step is scored against. Written before retrieval exists, so they are not tuned to it.

**Scope (Kai, 2026-12-11):** internkontrollforskriften (`FOR-1996-12-06-1127`) and arbeidsmiljøloven (`LOV-2005-06-17-62`). Search later runs over all 91,570 chunks, so wrong hits from other laws count as misses.

**Layout:** a new top-level folder `testsets/`, committed to git (not in `data/`, because it is hand-made and cannot be rebuilt).

- `testsets/questions.jsonl`: one question per line.
- `testsets/handbooks/<id>.md`: the made-up handbooks.
- `testsets/handbooks/<id>.answers.json`: one answer sheet per handbook.
- `testsets/README.md`: what is in the folder, how it was made, and that the companies are invented.

**Question format** (`questions.jsonl`):
- `id`: `q001` … 
- `question`: the question as a user would type it.
- `language`: `nb`, `nn` or `en`.
- `kind`: `lookup` (one fact or number), `plain` (everyday words with no legal terms, e.g. "kan sjefen min kreve at jeg jobber søndag?"), `multi` (needs two or more paragraphs), `not_covered`.
- `relevant_ids`: chunk ids that answer it, most important first. A hit on any of them counts for hit rate, and MRR uses the first one found. Empty for `not_covered`.
- `answer`: a short reference answer in the question's language, with the § cited in the text.
- `split`: `dev` or `test`. About 30 % are `test`. They are only used for the final published scores and are never looked at while tuning.

**Mix (about 100):** about 60 nb, 20 nn and 20 en. About 15 are `not_covered`, meaning questions that no Norwegian law answers (company-specific facts, statistics, other countries' law, opinions). They must not have a near-answer in aml. About 15 are `multi` and about 20 are `plain`. Spread the questions over all of aml (chapters 1–19, weighted towards chapters 2–7, 10, 12, 14 and 15) and ikf §§ 1–7. Use ids exactly as they appear in `data/chunks.jsonl`, including `#1`/`#2` parts for split paragraphs.

**Handbooks:** three, written in Norwegian, each 1,500–3,000 words, and each starting with the line "SYNTETISK EKSEMPEL – oppdiktet virksomhet, laget for testing." Company names contain "Eksempel" so they can never be mistaken for real firms.
- `A`: Bygg Eksempel AS, construction, 120 employees, Bokmål. Thorough, with a few partial or missing points.
- `B`: Kafé Eksempel AS, café/catering, 12 employees, Bokmål. Thin, so many points are missing.
- `C`: Havbruk Eksempel AS, fish farming, 45 employees, **Nynorsk**. Mixed coverage.
Every section heading starts with a passage id, e.g. `## A-3.2 Risikovurdering`. The passage id is what the gap check cites on the handbook side. Gaps should be realistic and sometimes subtle, such as a risk assessment that exists but has no follow-up plan (partial), not only missing sections.

**Answer sheet** (`<id>.answers.json`): `handbook`, `company`, `employees`, `sector`, and a `requirements` list. Each requirement entry holds:
- `chunk_id` and `point` (e.g. `FOR-1996-12-06-1127/§5`, `nr. 6`, or `LOV-2005-06-17-62/§3-1`, `(2) c`).
- `status`: `covered`, `partial`, `missing` or `not_applicable` (e.g. a working environment committee (AMU) for a firm under 30 employees where no party has asked for one, aml § 7-1).
- `passages`: handbook passage ids that support the status (empty for `missing`).
- `note`: one line on why, especially for `partial`.

**Requirements on every sheet (the same list for all three, about 30):**
- ikf § 5 second ledd nr. 1–8, plus "skriftlig dokumentasjon" of nr. 4–8.
- aml § 3-1 (2) a–h.
- aml § 3-2 (1) a–c, (2) and (3).
- aml § 2A-6 (routines for internal whistleblowing), § 3-3 (occupational health service), § 3-5 (HMS training for the employer/leaders), § 4-3 (psychosocial work environment, harassment), § 5-1 (recording injuries), § 6-1 (safety representative) and § 7-1 (AMU).
These pairs of chunk id and point become the keys for item 3's requirement list.

**Code:**
- `rag/testsets.py`: `load_questions(path)`, `load_answer_sheet(path)`, `handbook_passage_ids(markdown_text)`, and `validate_questions(questions, chunk_ids)` and `validate_answer_sheet(sheet, passage_ids, chunk_ids)`, which return a list of error strings (unknown chunk id, duplicate question id, bad language/kind/split/status, `not_covered` with ids, other kinds without ids, `missing` with passages, unknown passage id, and a requirement key missing from the agreed list).
- `scripts/check_testsets.py`: loads `data/chunks.jsonl`, validates everything and prints counts by language, kind, split and status. Exits non-zero on any error.
- Tests on small fixtures in `tests/fixtures/testsets/`.

**Done when:** the tests pass, `check_testsets.py` reports 0 errors, and a spot-check of 15 questions and one full answer sheet against the law text finds no wrong ids or wrong statuses.

**Built 2026-12-11:** `rag/testsets.py`, `scripts/check_testsets.py`, 25 new tests (41 in total) on fixtures in `tests/fixtures/testsets/`, and the data in `testsets/`: 100 questions (nb 60, nn 20, en 20; lookup 50, plain 20, multi 15, not_covered 15; dev 70, test 30), handbooks A (1,727 words), B (1,552) and C (1,622) with answer sheets, and a README. `check_testsets.py` reports 0 errors. Statuses: A covered 22, partial 7; B covered 4, partial 10, missing 13, not_applicable 2; C covered 20, partial 8, missing 1. All relevant ids were read from the chunk text of the two laws. Decisions taken while building:
1. The agreed requirement list is the constant `REQUIRED_KEYS` in `rag/testsets.py` (29 keys, item 3 starts from it). Points are written as `nr. 1`..`nr. 8` and `skriftlig dokumentasjon nr. 4-8` for ikf § 5, `(2) a`..`(2) h` for aml § 3-1, `(1) a`, `(1) b`, `(1) c`, `(2)`, `(3)` for aml § 3-2, and `(1)` for aml §§ 2A-6, 3-3, 3-5, 5-1, 6-1 and 7-1. For § 4-3 the point is `(1), (5)` (the duty to organise a sound psychosocial environment, and the ban on harassment).
2. `validate_answer_sheet` reports both a key that is not on the agreed list and a listed key that is missing from the sheet, and also flags a duplicate key, `covered`/`partial` without passages, and `partial` without a note. These checks go beyond the list in the design.
3. A new `validate_handbook` checks the SYNTETISK EKSEMPEL first line, that "Eksempel" appears, 1,500–3,000 words and unique passage ids. `check_testsets.py` runs it on every handbook.
4. A passage id is any heading of the form `X-n` or `X-n.n`, at any heading level, so a parent heading such as `A-2` counts as a passage id as well as `A-2.1`.
5. The split is fixed by position: question numbers ending in 2, 5 or 8 are `test`, which gives exactly 30 and spreads them over all kinds and languages.
6. Handbook A has no `missing` requirement. Its gaps are all `partial` (risk assessment without action plan, no assessment of the working environment when changes are planned, noise measured but no health examinations, no psychosocial survey, injuries but not illness registered). Handbook B has `not_applicable` for aml § 3-2 (3) (no work with special danger) and § 7-1 (under 30 employees). aml § 3-3 is `missing` in B, because the law asks the employer to assess the need for a company health service, and B has no such assessment.
7. The questions cover ikf §§ 1–6 and aml chapters 1, 2, 2A, 3–7, 9–12, 14, 15 and 17–19. Chapters 8, 13 and 16 have no question of their own, which is thinner than the design asks for ("spread over all of aml"). They can be added later without touching the rest.
8. **Open, for Kai:** handbook C is a salmon farm. aml § 1-2 (2) a exempts "fangst og fiske" and seafaring. I treated land and cage-based fish farming (oppdrett) as covered, so the requirements apply. I have not checked how Arbeidstilsynet reads this for work on board vessels. If that matters, say so and I will make the answer sheet reflect it.
9. The answer sheet statuses were judged by me alone, once. The spot-check by Kai (TESTING-NOTES) is the second look.

### 3. Requirement list (designed after item 2)

Turn the chosen paragraphs into a list of individual, checkable requirements, each with its citation. Example: "Arbeidsgiver skal kartlegge farer og problemer…" → internkontrollforskriften § 5 andre ledd nr. 6. The first version can be hand-curated for the HMS scope; automatic extraction comes after we have scores to compare against.

**Design (2026-12-11):**
- One hand-curated file, `requirements/hms.json` (committed; hand-made, cannot be rebuilt). Exactly one entry per key in `REQUIRED_KEYS` (29), in that order, so the answer sheets line up one to one.
- Each entry: `id` (`hms-01`..`hms-29`), `chunk_id`, `point` (as in `REQUIRED_KEYS`), `citation` (display text, e.g. "internkontrollforskriften § 5 andre ledd nr. 6"), `law_text` (the exact words from the chunk that state the duty; must be a substring of the chunk text, so it is always traceable), `requirement` (one short Bokmål sentence saying what the handbook must show, e.g. "Handboka beskriver hvordan farer kartlegges og risiko vurderes."), `evidence` (2–4 short phrases a reviewer would look for), `applies_when` (null, or a rule: `{"min_employees": 30}`, `{"special_danger": true}`; with a `note`), and `url` (copied from the chunk).
- `rag/requirements.py`: `load_requirements(path)`, `validate_requirements(reqs, chunks_by_id)` returning error strings (unknown chunk id, `law_text` not found in the chunk, key set not equal to `REQUIRED_KEYS`, duplicate id, url mismatch, bad `applies_when`), and `applies(req, company)` taking `employees` and flags from an answer sheet.
- `scripts/check_requirements.py`: validates against `data/chunks.jsonl`, prints the count and any errors, and checks that `applies()` gives `not_applicable` exactly where the three answer sheets say so. Exits non-zero on error.
- Tests on a small fixture list and fixture chunks in `tests/fixtures/requirements/`.

**Done when:** tests pass, `check_requirements.py` reports 29 requirements and 0 errors, and a TESTING-NOTES line asks the tester to read five `law_text`s against lovdata.no.

**Built 2026-12-11:** `requirements/hms.json` (29 entries `hms-01`..`hms-29`, in the order of `REQUIRED_KEYS`; 2 with `applies_when`: aml § 3-2 (3) and § 7-1), `rag/requirements.py` (`load_requirements`, `validate_requirements`, `applies`), `scripts/check_requirements.py` and 14 new tests (55 in total) on fixtures in `tests/fixtures/requirements/`. `check_requirements.py` reports 29 requirements, 0 errors, and `applies()` matches the `not_applicable` entries of all three sheets (B: 2, A and C: 0). Every `law_text` excerpt was copied from the chunk text and is checked as a substring. Decisions taken while building:
1. `law_text` is a list of one or more verbatim excerpts (not one string), so § 4-3 (1), (5) can quote both ledd. Each excerpt must be a substring of the chunk text; numbering and letters ("6.", "c.") are left out of the excerpts.
2. aml § 7-1: the AMU duty starts at 30 employees (the text says 30, not 50). Rule `{"min_employees": 30}`. The text also requires an AMU between 10 and 30 employees if a party demands it, and the authority can order one below 30; the rule does not model these, and the `note` says so.
3. aml § 3-2 (3) uses `{"special_danger": true}`. The sheets had no such field, so `applies()` reads an optional `special_danger` flag from the company info, and a missing flag counts as true (a requirement is never dropped by accident). I added `"special_danger": false` to `testsets/handbooks/B.answers.json` (the cafe); A and C rely on the default. This is the only change to the answer sheets, and no status was touched.
4. `applies_when` must be null or an object with `min_employees` and/or `special_danger` and a non-empty `note`; all given rules must hold. `validate_requirements` also checks 2–4 evidence phrases, the order of the entries, and takes an optional `keys` argument so tests can use a small key list.
5. `citation` for the written-documentation entry is "internkontrollforskriften § 5 tredje ledd (skriftlig dokumentasjon av nr. 4 til 8)"; its `law_text` is the sentence "Skriftlig dokumentasjon etter denne forskrift skal minst omfatte annet ledd nr. 4) til og med nr. 8) i denne paragraf."
6. Left for later: the 10–30 AMU case, a real definition of "særlig fare" (now a flag set by hand per company), and `requirement` wording is mine alone until the TESTING-NOTES check.

### 4. Retrieval with scores (designed after item 3)

Compare keyword search (BM25), Norwegian embeddings and a hybrid of both, and report hit rate and MRR on both test sets. Needs Kai's approval for any new library or model download.

**Design (2026-12-11):** two parts. 4a uses only the standard library and is built first. 4b needs Kai's approval.

*The two test sets:*
- **Law questions:** each question in `testsets/questions.jsonl` is searched against all 91,570 chunks. A hit is a retrieved chunk whose id, with any `#n` part suffix removed, is in `relevant_ids`. `not_covered` questions are left out of hit rate and MRR. For them the report gives the top score, which item 5 can use to set a "not covered" threshold.
- **Requirements → handbook:** each of the 29 requirements in `requirements/hms.json` is used as a query (`requirement` + `evidence` phrases) against the passages of handbooks A, B and C (the text under each heading that carries an id such as `B-4.1`, up to the next heading, is one passage with that id). A hit is a passage listed in that requirement's `passages` on the answer sheet. Requirements that are `missing` or `not_applicable` are left out, because they have nothing to find.
- Metrics: hit@1, hit@5, hit@10 and MRR@10, given for each split (`dev`, `test`) and language for the questions, and for each handbook for the requirements. Tuning is done on `dev` only, and `test` is reported but never tuned on.

*4a: keyword search and the scoring harness (standard library only):*
- `rag/text.py`: `tokenize(text)` lowercases, splits on letters and digits (keeping æøå and `§`-references such as `10-6` as tokens), and drops a short Norwegian/English stopword list. `stem(token)` is a light Norwegian suffix stripper (‑ene, ‑ane, ‑er, ‑en, ‑et, ‑a, ‑e…; minimum stem length 4), so "arbeidstakere" and "arbeidstaker" match. It is kept small and tested on word pairs.
- `rag/bm25.py`: `BM25Index(docs, k1=1.2, b=0.75)` with an inverted index, `search(query, k) -> list[(id, score)]`, and `save(path)`/`load(path)` (gzip JSON in `data/`).
- Document text for the law index is `short_title` + `paragraph` + `paragraph_title` + `chapter` + `text`, so a query that names a § or a law ("aml. § 10-6") can match.
- `rag/handbooks.py`: `split_passages(markdown)` returns `(passage_id, heading, text)` for every heading with an id (skipping passages with no body text), using the heading pattern in `rag/testsets.py`.
- `rag/evaluate.py`: `score(ranked_ids_per_query, relevant_per_query, ks=(1,5,10))` returns hit@k and MRR. `law_runs(search_fn, questions)` and `handbook_runs(search_fn, reqs, sheets)` build the runs. Any retriever with a `search(query, k)` method can be scored.
- `scripts/build_bm25.py` builds `data/bm25_law.json.gz`. `scripts/evaluate_retrieval.py --method bm25 [--split dev|test|all]` prints one table and writes `data/results/<method>.json`. The numbers are also added to a committed `docs/RESULTS.md` (date, method, metric table), so every change has published scores (VISION point 4).
- Tests on fixture chunks and a tiny handbook: tokenizer and stemmer, BM25 ranking order on a toy corpus, metric arithmetic on hand-worked cases, part-suffix matching and passage splitting.

*4b: embeddings and hybrid (needs Kai's approval of the library and model download):*
- `rag/embed.py` wraps the embedding model behind `encode(texts) -> list[vector]`. The model is the only part that uses a new library. Vectors are stored as a numpy `.npy` file in `data/` (numpy is already installed), and search is a cosine top‑k.
- Long chunks are cut into windows of the model's maximum length with overlap. A chunk's score is its best window, which handles the 2,139 chunks over 400 words (longest 11,849).
- Hybrid: reciprocal rank fusion of BM25 and embeddings (`1/(60+rank)`, summed). A weighted variant is tried on `dev` only.
- `scripts/build_embeddings.py` runs in the background on CPU and can resume after a stop.

**Done when:** 4a: tests pass and `docs/RESULTS.md` has the BM25 row for both test sets. 4b: the embedding and hybrid rows are added, and the method that item 5 will use is chosen from `dev` scores.

**Built 2026-12-11 (4a):** `rag/text.py` (tokenizer, light stemmer), `rag/bm25.py`, `rag/handbooks.py`, `rag/retrieval.py` (law chunk text), `rag/evaluate.py`, `scripts/build_bm25.py` (about 25 s, writes `data/bm25_law.json.gz`) and `scripts/evaluate_retrieval.py`. 12 new tests (67 total). BM25 scores for both sets are in `docs/RESULTS.md`; no tuning was done (k1, b at defaults). Left for 4b: embeddings, hybrid, and choosing the method for item 5.

**Code built 2026-12-11 (4b, no scores yet):** `rag/embed.py`, `scripts/build_embeddings.py`, new `--method` values and `--weight`/`--tune` in `scripts/evaluate_retrieval.py`, 9 new tests (76 total, fake encoder). Both models download and load. Still to do: run the two full builds, evaluate, tune the hybrid weight on dev, add rows to `docs/RESULTS.md`, choose the method for item 5.

Measured on 500 random chunks, CPU, 12 cores: nb-sbert 5.9 chunks/s (4.9 windows per chunk), full build about 4.3 h; bge-m3 1.6 chunks/s (1.18 windows per chunk), full build about 15.6 h.

Decisions inside item 4b:
1. bge-m3 windows are capped at 510 tokens (it accepts 8192; 512 keeps cost and quality sane). nb-sbert windows are 73 tokens (its limit is 75 with two special tokens). Overlap is one fifth of the window.
2. Vectors are stored as float16 in 500-chunk batch files in `data/emb_<model>/` (resume works at batch level; settings changes refuse to resume).
3. Hybrid fuses the top 100 of each side; the weighted variant weights only the embedding side (BM25 = 1), scanned with `--tune` on dev only.
4. Handbook passages are embedded at evaluation time with the same windowing.

Decisions inside item 4a:
1. The stemmer strips up to two suffixes from -ene, -ane, -er, -en, -et, -a, -e (min stem 4 letters), so "arbeidstakere" and "arbeidstaker" meet. No stripping of -s.
2. Tokens keep `10-6`-style references as one token; `§` itself is dropped, so "§ 10-6" matches on "10-6".
3. Requirement queries join `requirement` and all `evidence` phrases. Requirements are matched to answer-sheet entries by (chunk_id, point), not by list order.
4. A handbook passage is indexed as heading + body; each handbook is its own index.
5. Law ranking is cut to the top 50 chunks, `#n` suffixes removed and repeats dropped before scoring, so hit@10 counts ten distinct paragraphs.
6. Law questions report 60 dev and 25 test (not_covered left out); handbook runs are over all 71 covered/partial requirements, with no dev/test split (the plan gives none for them).
7. The report also prints top-score ranges for `not_covered` vs answerable questions, as input to item 5.

**Scored 2026-12-12 (4b):** both full builds ran on CPU (nb-sbert about 3 h, bge-m3 11 h 14 min, 91,570 chunks). Scores in `docs/RESULTS.md`. Decisions:
1. Law search for item 5: bge-m3 alone (dev MRR@10 0.620, hit@10 0.833, against 0.219 / 0.450 for BM25). Hybrids lose on law questions at every weight tried on dev (best 0.571 at weight 3), because BM25 adds noise for nynorsk and English.
2. Handbook passage search for item 5: hybrid-bge-m3 at equal weight (hit@10 1.000 and MRR 0.832 over all 71). hybrid-nb-sbert is slightly higher (0.852), but it would need a second model loaded; the difference is small, and the handbook set has no held-out split.
3. A score cut-off cannot tell "not covered" questions apart (the bge-m3 ranges overlap), so item 5 has the language model judge it.
4. Left for later: English questions are the weakest group (dev hit@10 0.667); translating the question or a stronger model are options after item 5.

### 5. Gap check and answering with citations (designed after item 4)

For each requirement, find the matching handbook passages and judge covered / partly / missing, with citations on both sides. Score it against the answer sheets. Needs Kai's choice of language model first (see VISION "Still open").

**Design (2026-12-12):** Kai chose a local open model through Ollama (VISION 2026-12-12). Two parts: 5a gap check (the showpiece, built first), 5b answering law questions.

*Model choice (trial 2026-12-12):* three models that fit the 12 GB B580 were given the 85 applicable requirement/handbook pairs, each with its gold passages plus filler passages, and asked for covered / partial / missing (thinking off, temperature 0). This tests the judgment only, not retrieval.

| model | right (of 85) | speed |
|---|---|---|
| qwen3.5:9b | 77 | 60 tok/s |
| gemma4:12b | 72 | 60 tok/s |
| ministral-3:14b | 62 | 26 tok/s (does not fit fully on the GPU) |

qwen3.5:9b is the default. All runs go through one `--model` flag, so any Ollama model (or a paid API later) can be scored the same way. The trial looked at all three handbooks once to pick a model; prompt tuning after this uses A and B only (below).

*Shared: the model client.*
- `rag/llm.py`: `OllamaChat(model, url="http://localhost:11434", num_ctx=8192)` with `complete_json(system, user) -> dict` (stdlib `urllib`, `format: "json"`, temperature 0). It records the model name and Ollama's token counts. Everything else takes a `complete_json` callable, so tests use a fake model. The CLAUDE.md rule "no network calls inside `rag/`" becomes "no calls to outside services; the local model server is passed in".
- One retry if the answer is not valid JSON or not in the allowed shape; after that the result is `status: "error"`, which is never silently counted as right.

*5a: gap check.*
- `rag/gapcheck.py`: `check_handbook(markdown, company, reqs, searcher, complete_json, k=8) -> report`. For each requirement: if `applies(req, company)` is false → `not_applicable` without asking the model. Otherwise search the passages with hybrid-bge-m3 (item 4 choice; hit@5 0.958, hit@10 1.000, so top 8 is shown) using `requirement_query(req)`, show the model the law citation, `law_text`, `requirement`, `evidence` and the 8 passages with their ids, and ask for `{"status", "passages", "reason"}` with `reason` in Bokmål.
- Traceability: each finding carries `req_id`, `chunk_id`, `citation`, `url`, the `law_text` excerpts and the cited passage ids with their headings. Passage ids that the model gives but were not shown are dropped and counted. A `covered`/`partial` finding with no valid passage id becomes `partial` with a flag, so no "covered" finding exists without a passage to click.
- Scoring, `rag/evaluate.py` `gap_scores(report, sheet)`: status accuracy over applicable requirements, a 3×3 confusion table, and recall and precision for gaps (a finding of `partial` or `missing`, against the sheet's), because missing a gap is the worst error for a compliance tool. Passage citation precision and recall against the sheet's `passages` for covered/partial.
- `scripts/gap_check.py --handbook A|B|C|all [--model] [--k]` prints the report (one line per requirement: status, §, passage ids, reason) and writes `data/results/gap_<model>_<handbook>.json`; with an answer sheet present it prints the scores. Results go into `docs/RESULTS.md`.
- No dev/test split exists for handbooks. Rule from now on: prompt wording is tuned only on A and B; C is the held-out handbook and is reported but never tuned on.

*5b: answering law questions.*
- `rag/answer.py`: `answer_question(question, searcher, chunks_by_id, complete_json, k=8)`. Search all chunks with bge-m3 (item 4 choice), show the model the top 8 chunks with an id, citation line (law short title, §, ledd) and text, and ask for `{"answer", "sources": [ids], "not_covered": bool}`. The answer is in the question's language, uses only the sources, and says so when they don't cover it. Sources not in the shown set are dropped; an answer with no valid source becomes `not_covered`.
- Scoring on `dev` only while building, `test` reported once at the end: not_covered precision and recall (the 15 not_covered questions), citation hit (a cited id, without `#n`, is in `relevant_ids`) and citation precision. Answer wording is checked by a person, not a model: a TESTING-NOTES line asks the tester to read 10 answers against their reference answers.
- `scripts/ask.py "spørsmål"` prints the answer with its citations and lovdata.no links. `scripts/evaluate_answers.py --split dev|test [--model]` writes `data/results/answers_<model>.json` and prints the table.

*Tests:* fake `complete_json` returning fixed and broken JSON; prompt contains citation, law text and passage ids; not_applicable skips the model; unknown passage ids dropped; covered with no passage downgraded; retry then error; gap_scores and answer scores on hand-worked cases; `OllamaChat` request body built correctly (no server needed).

**Done when:** tests pass; `gap_check.py --handbook all` and `evaluate_answers.py --split dev` run end to end on the GPU; scores for both are in `docs/RESULTS.md`; TESTING-NOTES has lines for reading five gap findings against the handbook and lovdata.no, and for reading 10 answers.

**Built 2026-12-12:** `rag/llm.py` (OllamaChat, `ask_checked` with one retry), `rag/gapcheck.py`, `rag/answer.py`, `gap_scores` and `answer_scores` in `rag/evaluate.py`, and scripts `gap_check.py`, `evaluate_answers.py`, `ask.py`. CLAUDE.md rule for `rag/` updated. 17 new tests (93 in all). Scores are in `docs/RESULTS.md`: gap accuracy A 1.000, B 0.852, C (held out) 0.793; gap recall 1.000 / 1.000 / 0.778; dev answers not_covered precision 0.750 / recall 0.900, citation hit 0.767. `--split test` has not been run. Left: no model comparison run yet (ministral-3:14b and gemma4:12b can be scored with `--model`); English and nynorsk answers are the weakest groups; citation precision (0.384) is low because the model cites a related chunk beside the right one.

Decisions inside item 5:
1. Passage and chunk text shown to the model is cut at 1500 characters (passages) and 1800 characters (law chunks) so 8 of them fit in `num_ctx` 8192.
2. The model's ids are stripped of whitespace and `[ ]` before checking against the shown ids (the model sometimes copies the brackets from the prompt).
3. The answer prompt was tuned on dev only, in three steps (cite at most two or three chunks; ids written exactly as shown, without brackets). Its first version cited too many chunks and refused 12 answerable questions (not_covered precision 0.455, citation precision 0.259). The gap prompt was not changed after the first run.
4. Scoring details not in the design: gap accuracy counts `error` as wrong; passage precision/recall are micro-averaged over requirements that are covered or partial on the sheet (a requirement judged `missing` cites nothing, so it lowers recall); citation precision is over all ids cited on answerable questions; `not_covered` precision/recall treat an `error` answer as not saying not_covered.
5. `special_danger` defaults to true for handbooks (the answer sheets have no such field), as `applies` already does.
6. Answer results are written per split: `data/results/answers_<model>_<split>.json`, so a later `test` run does not overwrite the dev run.
7. Run times: gap check about 2 minutes per handbook (about 1.5 s per requirement), dev answers 7.5 minutes for 70 questions. These were measured with nothing else using the GPU, except handbook A (619 s), which shared the GPU with another model trial.

**Fixes after testing (design 2026-12-12):** the TESTING-NOTES read-through found: answers in Bokmål to nynorsk and English questions; sector rules (ships, household work) presented as the general rule, with their paragraphs cited; conditions dropped (written agreement); one English question refused because search never found the paragraph (aml. § 6-1 was not in the top 8); in the gap check, a `not_applicable` finding with no reason, a passage overlooked and a narrow passage taken as covering a general duty.

*Answers (tuned on dev only; test is not run again):*
1. `rag/language.py` `detect_language(text) -> "nb"|"nn"|"en"`: word lists (English function words; nynorsk markers such as ikkje, kva, korleis, eg, frå, berre, vere, dei, ein, eit, mykje, kor). Checked against the 100 labelled test questions (target: all right) in a unit test on a sample.
2. The answer prompt ends with a line in the question's language: "Skriv svaret på bokmål." / "Skriv svaret på nynorsk." / "Write the answer in English." `scripts/evaluate_answers.py` adds a column: share of answers whose detected language equals the question's.
3. Prompt rules added: give the general rule first, with its conditions; if a source is limited to a sector or group (ships, household work, a named industry), say so or leave it out, never present it as the general rule; cite only sources that state the rule the answer gives.
4. Search for nynorsk and English questions: the model first rewrites the question as a Bokmål search query (one extra short call, JSON `{"query": "..."}`); the law search runs on both and fuses with reciprocal rank fusion (`Hybrid` logic, equal weight). Bokmål questions are searched as now. If the rewrite fails, the original question alone is used. Kept only if dev citation hit for nn/en rises without lowering nb.

*Gap check (tuned on A and B only; C reported once after):*
5. `not_applicable` findings get a reason from the rule, in Bokmål, e.g. "Gjelder bare virksomheter med minst 10 arbeidstakere (virksomheten har 4)."
6. Prompt rules added: cite every passage that helps meet the requirement, not only the first; `covered` only if the handbook meets the duty in general, not just for one case or one group.
Kept only if A and B accuracy and gap recall do not fall.

*Done when:* tests pass; dev answers and gap A/B rerun with scores in RESULTS.md; C rerun once; a TESTING-NOTES recheck line for the answers and the gap findings.

**Built 2026-12-12:** points 1-5 kept; point 6 dropped. `rag/language.py`, language line, prompt rules and the Bokmål rewrite for nn/en in `rag/answer.py` (`--no-rewrite` on both scripts), language match column, `not_applicable` reasons. 101 tests. Dev: language match 0.714 → 1.000, not_covered precision 0.750 → 0.900, citation hit 0.767 → 0.800 (nn 0.667 → 0.833). Gap A/B unchanged (1.000 / 0.852), so C was not rerun. Left: sector paragraphs are still cited beside the general one (citation precision 0.388); English search is still the weakest (hit 0.667); hms-09 and hms-21 (passage overlooked, narrow passage taken as covering) are not fixed.

Decisions inside the fixes:
8. English marker words that are also Norwegian (for, at, by, a) are left out of the detector's English list; it gets all 100 test questions and all 70 dev answers right.
9. The rewrite is skipped for questions detected as Bokmål. Fusion is a small `fuse()` in `rag/answer.py` (two queries, one searcher), RRF k 60, depth 50.
10. Point 6 dropped: both stricter gap rules lowered B accuracy (0.852 → 0.704 / 0.778), mostly by turning `missing` into `partial`.
11. The `not_applicable` reason is built in code from `applies_when`, not by the model.

**Core-law preference (design 2026-12-12, VISION 2026-12-12):** the weekly-hours question fails because aml. § 10-4 is not in the top 8; sector regulations that repeat it rank higher. `rag/answer.py` re-ranks the search's top 50: chunks whose document is in `CORE_DOCS` (LOV-2005-06-17-62 arbeidsmiljøloven, FOR-1996-12-06-1127 internkontrollforskriften) are favoured. Two forms are measured on dev search only (hit@8, no model): (a) reserve r of the 8 slots for the best core chunks, (b) add a bonus b to their score. The best on dev is built, with `--no-core` to switch it off; then dev answers are rerun. Caveat for the scores: 83 of the 83 relevant ids in dev are in these two documents, so the test set rewards this choice more than real use would; RESULTS.md says so. Not_covered precision must not fall.

**Built 2026-12-12:** `prefer_core` in `rag/answer.py` with 3 reserved places (`CORE_DOCS`, `CORE_SLOTS`), `--no-core` on `ask.py` and `evaluate_answers.py`, 3 tests (104 in all). Dev: citation hit 0.800 → 0.933, citation precision 0.388 → 0.492, not_covered precision 0.900 → 1.000. The weekly-hours answer now builds on aml. § 10-4.

Decisions:
12. Reserve places rather than a score bonus: same hit at 3 places, fewer core chunks crowding out other laws (2.9 of 8 against 4.8 for bonus 0.08).
13. Added one answer-prompt rule after the first dev run: questions about another country's rules or about one company are not covered. Without it, the Denmark holiday question (q056) was answered from Norwegian ferieloven. q059 (about Kafé Eksempel AS) is still answered from general law.

### 6. Simple web interface (designed after item 5)

Upload a handbook, get a gap report, and click any finding to see both the § and the handbook passage. A question box is included too.

**Design (2026-12-12):** one local web page, served from Kai's PC on `127.0.0.1` only (nothing reaches the internet; a public demo needs Kai's yes, VISION "Still open"). Standard library only: `http.server.ThreadingHTTPServer`, one HTML file with plain JavaScript and CSS, no build step, no new package. User-facing text in Bokmål.

*The page, two tabs:*
1. **Gapanalyse** (opens first). Choose a file or one of the three example handbooks (labelled "Syntetisk eksempel"). Fill in the company: name, number of employees, "særlig fare for liv eller helse" (yes/no); for an example these come from its answer sheet. Press "Kjør gapanalyse". A progress line counts requirements (n of 29); findings appear as they are judged (about 2 minutes in all).
   - Top: counts per status (dekket / delvis / mangler / gjelder ikke) and a one-line note that the judgments come from a language model and must be checked.
   - A list, one row per requirement: status badge (colour plus word, so it reads without colour), the requirement sentence, the § citation. Filter by status; gaps first by default.
   - Click a row → a detail panel with both sides: left, the law (citation, the `law_text` excerpts, the whole paragraph from the chunk, the lovdata.no link); right, the handbook passages the finding cites (id, heading, full text), and the model's reason. `not_applicable` shows its rule reason. Flags ("no valid passage cited", dropped ids) are shown, not hidden.
   - For an example handbook: each row also shows the answer sheet's status where it disagrees, and the scores (accuracy, gap recall) are shown on top. This is the "quality shown, not claimed" point.
   - "Last ned rapport" saves the report as JSON (the same shape `gap_check.py` writes) and "Skriv ut" gives a clean print view.
2. **Spør om loven.** A question box (Bokmål, nynorsk or English). The answer, then its citations as a list; click one to see the paragraph text and the lovdata.no link. A `not_covered` answer is shown as "Kildene dekker ikke spørsmålet". Search goes over all laws, as `ask.py`.

*Upload and passages:*
- Accepted files (VISION 2026-12-12): `.md`, `.txt`, `.docx`; no PDF. A `.docx` is read with `zipfile` and `xml.etree` (paragraphs, and Heading 1–6 styles become `#` headings), so it needs no package. Max 2 MB.
- `rag/handbooks.py` `split_any(markdown) -> [(id, heading, text)]`: if the text has the test sets' ids (B-4.1), use `split_passages` as now. Otherwise passages are made from headings: each heading's body gets an id from its position (`1`, `1.2`, `1.2.3`); a body longer than about 1,500 characters is cut at paragraph breaks into `1.2a`, `1.2b`. A text with no headings is cut into paragraphs of about 800 characters, ids `P1`, `P2`. Every passage keeps its id, heading and full text, so every cited id can be shown.
- Uploaded handbooks and reports live in memory only, for as long as the server runs; nothing is written to disk unless the user downloads it.

*Server, `rag/web.py` (logic) and `scripts/serve.py` (start-up):*
- `scripts/serve.py [--port 8000] [--model qwen3.5:9b]` loads chunks, requirements, the bge-m3 encoder and the law index once (about 1 minute), checks that Ollama answers, then prints the address. Binds to `127.0.0.1` only.
- Routes: `GET /` the page; `GET /api/examples`; `POST /api/gap` (file or example id, company) → job id; `GET /api/gap/<job>` → status, progress, findings so far, and scores for an example; `POST /api/ask` → the `answer_question` result plus each cited chunk's text; `GET /api/chunk/<id>` → paragraph text, citation, url.
- Gap checks run in a background thread. One lock around the model, so a question and a gap check never use the GPU at once; a question asked during a gap check waits its turn and the page says so. `check_handbook` gets an optional `on_finding` callback for the progress; its results are otherwise unchanged.
- Errors are shown in plain Bokmål on the page: Ollama not running, file not readable, no passages found, a finding with `status: error`.
- Static files in `web/` (`index.html`, `app.js`, `style.css`). All model and file text is inserted as text, never as HTML.

*Tests (no server, no model, no network):* `split_any` on headings, long bodies, no headings, test-set ids; `.docx` reading on a small fixture made in the test with `zipfile`; `on_finding` called once per requirement; the route handlers called directly with a fake model and fake searchers (gap job runs to the end, ask returns citations with text, unknown chunk id → 404, file too large → 400); bind address is `127.0.0.1`.

**Done when:** tests pass; `python scripts/serve.py` starts, and in a browser: example B gives the same statuses as `gap_check.py --handbook B` with its scores; an uploaded `.docx` copy of handbook A without its ids gets a full report with clickable passages; the weekly-hours question gives 40 h with aml. § 10-4. TESTING-NOTES gets a line for this play-through. CLAUDE.md gets the run command.

Not in this item: login, more than one user at a time, storing reports, PDF, English page text, hosting.

**Built 2026-12-13:** `python scripts/serve.py` serves the two Bokmål tabs on loopback. Findings stream into a filterable report via one-second polling. Law details are fetched when opened. The download keeps the CLI report shape, separate from display fields. Print includes every requirement and its status, regardless of the filter. The model and search use the existing item 5 code. 118 tests pass.

1. Example company fields are read-only so the answer sheet always applies. Uploaded reports include the entered company name, use the filename as handbook id and have null scores.
2. Uploads use base64 in JSON, UTF-8 for text (optional BOM), a 2 MiB file limit and a 16 MiB decompressed Word XML limit. Duplicate passage ids are rejected to keep citations unambiguous.
3. Introductory text gets P ids. Skipped heading levels nest under the previous shallower heading. If no paragraph break fits, split at a line, word or character boundary.
4. One lock covers a whole analysis or question, including search. Token counts are per job. The server holds reports in memory until exit. The local encoder loads offline.

Live browser check with the adjacent checkout's data and local Ollama: B matched every status and score in the saved CLI report (accuracy 85.2%, gap recall 100%). The queued weekly-hours answer gave 40 hours and cited aml. § 10-4. A Word copy of A without ids returned 29 findings with clickable passages. The manual play-through remains open in TESTING-NOTES.

### 7. Public demo and write-up for the CV (designed 2026-12-13)

A static page anyone can open, showing the gap check and cited answers on the three synthetic handbooks and the test questions, with the scores beside them; and an English write-up an interviewer can read in ten minutes. Hosting and form are decided (VISION 2026-12-13): static files, public GitHub repo, GitHub Pages.

**Design:**

*Export, `scripts/export_demo.py` (logic in `rag/demo.py`):* runs on Kai's PC with the data, bge-m3 and Ollama, as `serve.py` does, and writes `site/`:
- `site/index.html`, `app.js`, `style.css`: copied from `web/`, the same page in static mode.
- `site/demo.json`: for each handbook A, B, C: company facts, every finding (status, reason, flags, cited passage ids), the full text of every cited passage, the answer sheet status and the scores. For each question in `testsets/questions.jsonl` (dev and test): question, split, language, answer, citations, reference answer and whether the citation hit. Every cited chunk once, with citation, text and lovdata.no url. The model name, the date and the git commit are stamped in.
- Takes about 10 minutes for the gap checks plus a few seconds per question. Re-run whenever the model or prompts change; `site/` is committed so Pages can serve it.

*Static mode in `web/app.js`:* if `demo.json` loads, the page needs no server.
- Gapanalyse: only the three examples, results shown at once (no progress wait). Upload and company fields are hidden; a line says "Egne håndbøker: last ned koden og kjør lokalt" with a link to the repo.
- Spør om loven: the free text box becomes a list of the prepared questions, filterable by split and language; picking one shows the answer, citations, the reference answer and hit/miss.
- A banner on every view: "Demo med forhåndsberegnede svar. Håndbøkene er oppdiktet. Svarene kommer fra en språkmodell og er ikke juridisk rådgivning." Plus the model name and date.
- Same page in local mode stays as it is; the existing tests keep passing, new tests cover the export shape and the static switch.
- Page text stays Bokmål; one short English paragraph at the top links to the write-up.

*Write-up, `README.md` (English), the repo front page:*
1. What it is and why: gap check against HMS law, quality shown, not claimed (why not plain legal Q&A: VISION 2026-12-06).
2. How it works: one diagram (law download → citable chunks → bge-m3 search → gap check / answer with citations → page), each step one paragraph.
3. Evaluation: how the test sets were made, dev/test split, never tuned on test; the tables from `docs/RESULTS.md` (retrieval MRR per method, gap recall per handbook, answer citation hit, not_covered precision, language match).
4. Known weaknesses, honestly (from HANDOFF: citation precision 0.49, nynorsk mixing, the q081 kind of error, two gaps missed in C).
5. Run it yourself: commands from CLAUDE.md. Link to the demo.
6. Data and licences: law text from Lovdata under NLOD 2.0 with attribution; handbooks are invented.

*Publishing (each step needs Kai's go at the time):*
- Before the repo goes public: check git history and files for secrets, personal data and absolute paths; check that nothing under `data/` was ever committed.
- Create the GitHub repo, push, turn on Pages from `site/`. Kai chooses the code licence then.

*Left out:* live questions, uploads, any hosted model, analytics.

**Built (2026-12-13, Codex Astra 6.3; 124 tests pass):** `rag/demo.py`, `scripts/export_demo.py`, static mode in `web/app.js` and `web/index.html`, `README.md`, `tests/test_demo.py`. The full export ran on Kai's PC (100 questions, A/B/C) into `site/`, which is committed; the page was checked in the browser with `python -m http.server`. Codex decisions: (1) out-of-scope questions show whether declining was correct; (2) a model error stops the export, so a half result is never published; (3) `--questions-limit` still runs all three handbooks; (4) the README tells the dev and test runs apart. The README's test table now uses this export (test hit 0.920, English 5/5). Left: `REPO_URL` and `DEMO_URL` placeholders in README and page, the code licence, and the publishing steps.

### 8. Sharper citations and ledd-true answers (designed 2026-12-13)

Goal: fewer extra citations (dev citation precision 0.49, test 0.46) without losing hits (dev 0.933), and answers that do not move a condition or exception from one ledd to another (q081 in test).

What the dev run shows (answers_qwen3.5-9b_dev.json, 60 answered questions): 56 of 65 extra citations are from another law than the reference, most from sector rules (skipsarbeidsloven 14, FOR-2022-06-03-969 8, FOR-2011-12-06-1355 8). The first source the model names is relevant in 48 of 60; 43 of 60 questions have one relevant paragraph.

Design:
1. **Quoted claims.** The answer reply becomes `{"answer": "...", "claims": [{"source": id, "ledd": n|null, "quote": "..."}], "not_covered": bool}`. Each claim names the source, the ledd number (the `(n)` marker in the chunk text, null if the chunk has none) and a short verbatim quote (a few words up to one sentence) that states what the answer says.
2. **Checked in code** (`rag/answer.py`, no model call): a claim counts when its source was shown and its quote, after normalising whitespace, quotes and case, is found in that ledd (or anywhere in the chunk when ledd is null). `sources` = verified claim sources in order, de-duplicated, at most three. Unverified claims are listed in `dropped_claims`. If no claim verifies on an answer that is not `not_covered`, ask once more with the reason; if it still fails, keep the old behaviour (model's sources, shown ones only) and set `"unverified": true` so the run reports how often that happens.
3. **Ledd in the citation.** Citations carry the verified ledd numbers: "Arbeidsmiljøloven § 15-3 andre ledd". Chunk ids and the Lovdata link stay at paragraph level, so scoring and traceability are unchanged.
4. **Prompt rules** added: each claim needs its own quote; a condition or exception applies only to the ledd it stands in, unless that ledd itself refers to another; cite a sector rule only when the question is about that sector.
5. **Correctness score.** `scripts/evaluate_answers.py --judge` asks the same local model, per answered question, whether the answer agrees with the reference answer: `agrees`, `partial` or `contradicts`, with a one-line reason. Reported beside hit and precision. `--judge-only <results.json>` scores an earlier run, so the old answers get a baseline. It is a rough check (the model judges itself), so it is used to compare runs, not as proof.
6. **Order of work:** build with tests on fixtures; score dev, tune the prompt only on dev; then one test run, which is the number published. The demo export and README are refreshed from that run.

Done when: dev citation precision clearly above 0.49 with hit at least 0.90, not_covered precision 1.000, language match 1.000; the judge score is no worse than the old answers; q081 judged on the single test run. Gap check is not touched.

**Changed after the first dev run (2026-12-13):** quoted claims made answers worse on dev (hit 0.867, judge agrees 0.525 against 0.933 and 0.667 for the old answers) and lifted precision only to 0.526. Nynorsk quotes were translated, and most extra citations are sector laws that say the same as the core law, so a quote check cannot catch them. Every dev and test reference is a core law. New design, with Kai's yes: back to the old answer format; when an answer cites a core law, other laws move to `see_also` ("Se også"), not counted as citations (on the old dev answers: hit 0.933, precision 0.787). The ledd rule stays in the prompt; the judge score stays. Ledd names in citations are dropped (they needed the quotes).

**Built (2026-12-13, Claude):** `core_first` in `rag/answer.py` (sources and `see_also`), the ledd rule in the prompt, "Se også" on the page and in the demo export, `rag/judge.py` and `--judge`/`--judge-only`/`--tag` in `scripts/evaluate_answers.py`. 129 tests pass. Dev: hit 0.950, precision 0.790. Test (one run): hit 0.880, precision 0.727, judge unchanged (RESULTS.md). Decisions: (1) quoted claims were built, scored and dropped (commit b5193d4, reverted); (2) `core=False` also switches off `core_first`. Left: q081's ledd error is not fixed (point 2 of the goal); demo export, README and the public site are not refreshed yet.

### 9. Ledd check after the answer (designed 2026-12-14)

Goal: fix the q081 kind of error (an exception from one ledd attached to a rule in another) without losing what item 8 gained. The prompt rule alone did not do it.

Design:
1. **Second model call** in `rag/answer.py`, `check_answer(question, reply_text, cited_chunks, language, complete_json)`, run only on answers that cite something. It gets the question, the answer and the full text of the cited chunks (sources and see-also), split by ledd. It is asked to go through each number, condition and exception in the answer, find the ledd it stands in, and say whether the answer attaches it to the rule in that ledd. Reply: `{"ok": bool, "problem": "...", "answer": "..."}`; when not ok, `answer` is the corrected text in the same language, with nothing new added.
2. **Code keeps it safe:** the corrected text is used only if it is non-empty and in the question's language; sources do not change. The result records `check: {"changed": bool, "problem": str}`; a failed check call leaves the answer as it was.
3. **On by default**, `--no-check` in `evaluate_answers.py` and `check=False` in `answer_question`. `--check-only <results.json>` runs the check on stored answers so the change is scored on the same answers.
4. **Tuned on dev only:** q081 must lose the exception; judge `contradicts` must not rise and `agrees` must not fall against the stored dev answers; language match stays 1.000. Then one test run.

Done when: the above holds on dev, tests pass, one test run is in RESULTS.md, and the demo export is refreshed if the test numbers hold.

**Built (2026-12-14, Claude):** `check_answer` and `only_deletes` in `rag/answer.py`, on by default; `--no-check` and `--check-only` in `scripts/evaluate_answers.py`. 133 tests pass. q081 fixed; dev judge agrees 0.633 → 0.667, test 0.760 → 0.800, contradicts unchanged (RESULTS.md). Decisions: (1) the first, broad check prompt rewrote 48 of 60 dev answers and was dropped for one that looks only for the moved-exception error; (2) the check may only strike words, enforced in code, because the model added text twice on dev (q017 added an "unless agreed" exception itself); (3) scored with `--check-only` on stored answers so before and after compare the same answers. Demo re-exported and README updated on Kai's go (2026-12-14), and pushed.


### 10. The company's own rule documents (designed 2026-12-14)

Goal: a company uploads its own rule documents (a licensed ISO standard, a tariff agreement, its own extra staff rules), reviews the requirements the model extracts from them, and checks its handbook against those as well as the law, with a citation on both sides (VISION 2026-12-14). Nothing uploaded leaves the machine.

Design:
1. **Stand-in documents (Claude writes them, hand-made, committed).** `testsets/rules/iso-standin.md`: an invented ISO-like "standard for personnel management", numbered clauses (4.1, 4.2, ...), about 20 "shall" duties, some clauses with none (scope, definitions). `testsets/rules/tariff-standin.md`: an invented tariff agreement (§ 1, § 2, ...: working hours, overtime pay, notice, leave). Both start with a line saying they are invented. Each gets a hand answer list `*.requirements.json` in the requirement format below, and one invented personnel handbook `testsets/handbooks/D.md` with an answer sheet `D.answers.json` giving its status against both hand lists. The ISO stand-in is dev, the tariff stand-in is test; tuning happens on the ISO one only.
2. **Splitting into clauses** in a new `rag/rules.py`: `split_clauses(text, doc_name)` gives `(clause_id, number, heading, text)` from numbered headings (`4.1`, `§ 3`, `Artikkel 5`, markdown headings). Clause ids are `rule:<doc>/<number>`. The files are .docx, .md, .txt or .pdf. PDF is read by a new `rag/pdf.py` (`pdf_to_text`, the only module that imports `pypdf`, approved 2026-12-14), and handbook upload takes PDF too. Tests use a tiny PDF fixture made by the test itself or committed under `tests/fixtures/`.
3. **Extraction:** `extract_requirements(clauses, doc_title, complete_json)`, one model call per clause. Reply: a list of `{requirement, evidence, quote}`, possibly empty. Code keeps it traceable: every `quote` must be a verbatim substring of the clause text, or the item is marked `unquoted` and shown that way in review, never dropped silently. Output uses the `requirements/hms.json` fields: `id` `<doc>-01`..., `chunk_id` = clause id, `point` = clause number, `citation` "<doc title> <number>", `law_text` = [quote], `applies_when` null, `url` null.
4. **Review on the page (VISION 2026-12-14):** new section "Egne regelverk". Upload a rule document → clauses and extracted requirements appear in an editable list: change the requirement text and evidence, delete, add a new one (a new one must name a clause; a quote is optional but must be in the clause if given). "Godkjenn" saves the list for the session (cleared on Ctrl+C like handbooks). "Last ned liste" / "Last opp liste" (JSON) so a reviewed list need not be reviewed again. Model and file text are shown as text nodes.
5. **Gap check against several sources:** the gap check form gets checkboxes: the law (HMS, on by default) and each approved rule list. `check_handbook` already takes any requirement list; the lists are joined. The judge prompt says "krav" with the source's name instead of "lovkrav". A finding from a rule document shows the clause text from the session store instead of a lovdata.no link (`/api/chunk/` also looks up uploaded clauses).
6. **Scoring** `scripts/evaluate_rules.py`: extraction against the hand list (a hand requirement is found when an extracted one has the same clause and quotes overlapping text; recall, precision, unquoted share), and the gap check on handbook D with the extracted list vs the hand list (status agreement as for A, B, C). Results go in RESULTS.md.

Done when: tests pass on fixtures; `evaluate_rules.py` reports extraction recall/precision on the ISO stand-in (dev) and one run on the tariff stand-in (test); the page lets you upload, review, approve and check; TESTING-NOTES gets a play-through line.

Build split: Claude writes the stand-in documents, hand lists and handbook D first (step 1). Then steps 2–6 go to Codex (Astra 6.3, medium effort) in a worktree.

PDF: Kai approved `pypdf` on 2026-12-14 (installed with pip).

**Step 1 built (Claude, 2026-12-14).** `testsets/rules/iso-standin.md` (Eksempelstandard ES 100, 24 hand requirements) and `tariff-standin.md` (Eksempeloverenskomsten, 17), each with `*.requirements.json`; handbook D (Butikk Eksempel AS, 1504 words) with `D.answers.json`: 24 covered, 7 partial, 10 missing. `check_testsets.py` validates them (quotes verbatim in the clause, chunk ids, every hand id has a status); 137 tests pass. Decisions: (1) hand ids are `iso-NN` / `tar-NN`; extracted lists still use `<doc>-NN`, and scoring matches on clause and quote overlap, not id. (2) Clause ids drop spaces: `rule:tariff-standin/§3`, `point` "§ 3". (3) Several requirements can share a clause, so D's sheet keys statuses by hand `id` and lists its rule documents under `sources`. (4) Traps: definitions that use «skal», «bør» recommendations, MERKNAD notes, an informative annex, § 11 (a duty of the parties, not the company).

**Steps 2–6 built (Codex Astra 6.3, reviewed and tuned by Claude, 2026-12-14).** `rag/rules.py` (split_clauses, duty_text, extract_requirements), `rag/pdf.py`, rule prompt in `rag/gapcheck.py`, section "Egne regelverk" in the page (upload, edit, delete, add, Godkjenn, Last ned/Last opp liste, source checkboxes on the gap check, PDF handbooks), `scripts/evaluate_rules.py`. 148 tests pass. Scores in RESULTS.md: ISO dev recall 0.96 / precision 0.82; tariff test recall 0.59 / precision 0.91; D status agreement with the hand list 21/24 and 15/17. Decisions: (1, Codex) a row whose quote is not in the clause stays in review marked unquoted, but carries no quote into citations. (2, Codex) extraction is scored by one-to-one quote overlap; D agreement is given overall and for matched rows. (3, Codex) example answer scores show only for HMS-only checks. (4, Claude) a repeated clause number (a list item, a year) is body text, not an error that blocks the upload. (5, Claude) quotes are compared with whitespace collapsed, since PDF text breaks lines mid-sentence. (6, Claude) notes (MERKNAD/NOTE) and pure «bør» sentences are hidden from the extraction model; a clause with nothing left is not sent. Left: test recall on the tariff style is weak; a second dev document in tariff style (rights, «betales», «har rett til») would let us tune for it without touching the test one. Browser play-through with the real model not yet run.

**Fix after testing (Claude, 2026-12-14).** Kai chose that findings from a rule list are named by the document, not the file: `document_title` in `rag/rules.py` takes the first unnumbered `#` heading before the first clause, the part before " – " ("Eksempelstandard ES 100"), else the file name. Word headings come through as `#` too. The list id (`doc`, used in clause ids and to refuse duplicates) still comes from the file name. `evaluate_rules.py` already passed this title to extraction, so the scores stand. 149 tests pass.

### 11. Personvern for ansattdata (GDPR) (designed 2026-12-15)

Second legal framework beside HMS (VISION 2026-12-14): check a company's personnel handbook against the privacy rules for employee data, with the same engine, citations on both sides and published scores.

**Sources (already in `data/chunks.jsonl`, no download):** personopplysningsloven `LOV-2018-06-15-38` (34 §§) with the GDPR articles as their own chunks (`LOV-2018-06-15-38/gdpr/a1`…`a99`), arbeidsmiljøloven kap. 9 (kontrolltiltak, §§ 9-1 to 9-6), forskrift om kameraovervåking i virksomhet `FOR-2018-07-02-1107`, forskrift om arbeidsgivers innsyn i e-postkasse `FOR-2018-07-02-1108`.

**Step 1, test data (Claude, written before any code, not tuned to it):**
- `requirements/personvern.json`, about 24 hand-made requirements `pv-01`…, in the `hms.json` format (verbatim `law_text`, `requirement`, `evidence`, `applies_when`, `url`). Draft list: purposes and data minimisation (art. 5), storage times and deletion (art. 5 nr. 1 e, art. 17), legal basis per processing (art. 6), health and union data (art. 9, pol § 6), police certificates only where law requires (art. 10, pol § 11), fødselsnummer only when needed (pol § 12), information to employees (art. 13), access requests and the one-month reply (art. 12 nr. 3, art. 15), correction (art. 16), record of processing (art. 30), processor agreements with payroll/HR suppliers (art. 28), security and access control (art. 32), breach notice to Datatilsynet within 72 hours (art. 33) and to employees (art. 34), DPIA for monitoring (art. 35), data protection officer (art. 37, only for public bodies or large-scale monitoring), transfer outside the EEA (art. 44/46, only if used), control measures need a fair reason and must not be disproportionate (aml § 9-1), discussion with union representatives and information before (aml § 9-2), e-mail access only on the stated grounds, with notice and the right to be present (e-postforskriften §§ 2–3), mailbox closed when employment ends (§ 4), camera signs and deletion within one week (kameraforskriften §§ 4, 6; only if cameras are used).
- Two invented personnel handbooks with answer sheets: E (dev, Bokmål, an IT services firm of 80 with cameras and a US cloud HR system, mixed) and F (test, held out, a 25-person accounting office in nynorsk, thin, no cameras). Same rules as A–D: "SYNTETISK EKSEMPEL", "Eksempel" in the name, sheet written after the handbook by reading the law text.
- `testsets/questions-personvern.jsonl`: 30 questions (20 dev, 10 test) in the `questions.jsonl` format, Bokmål, nynorsk and English, with 4 `not_covered`.
- `check_requirements.py` and `check_testsets.py` validate the new files.

**Step 1 built (Claude, 2026-12-15).** `requirements/personvern.json`: 28 requirements `pv-01`…`pv-28`, every `law_text` verbatim from its chunk; 4 with `applies_when` (art. 37 `public_body`, art. 46 `third_country`, kameraforskriften §§ 4 and 6 `uses_cameras`). Handbook E (Konsulent Eksempel AS, 80, Bokmål, dev): 16 covered, 6 partial, 5 missing, 1 not applicable. Handbook F (Rekneskap Eksempel AS, 25, nynorsk, test): 4 covered, 6 partial, 14 missing, 4 not applicable. `testsets/questions-personvern.jsonl`: q101–q130, 20 dev / 10 test, nb 20 / nn 5 / en 5, 4 `not_covered`. To check them I made the small part of step 2 that validation needs: `PERSONVERN_KEYS` and `FRAMEWORK_KEYS` in `rag/testsets.py`, answer sheets checked against their framework's keys, `applies_when` flags `uses_cameras`, `public_body`, `third_country` (missing flag counts as true) in `rag/requirements.py`, both check scripts loop over the frameworks and both question files. 152 tests pass; both checks report 0 errors. Decisions: (1) aml § 9-3 (health questions to job seekers) is in the list, so aml kap. 9 counts as personvern core from § 9-1 to § 9-6. (2) Art. 37 is modelled with `public_body` only; the large-scale monitoring cases are named in the note. (3) Art. 30 applies to every employer: HR processing is not occasional, so the under-250 exemption in nr. 5 never fits. (4) Traps on purpose: E asks job seekers for sick leave history, keeps camera footage 30 days, and makes monthly web-use reports; F keeps the mailbox open a year and has personnel files open to all on the server. The sheet marks these `missing` or `partial`, never `covered`. (5) Questions use ids q101+ so they never clash with q001–q100; `check_testsets.py` refuses a clash. Still to do in step 2: `not_applicable_reason` sentences for the new flags.

**Step 2, engine (Codex Astra 6.3):**
- A framework is a name, a requirement file, a key list, a gap-check role sentence and a page label. `rag/testsets.py` gets `FRAMEWORKS = {"hms": ..., "personvern": ...}`; answer sheets gain an optional `framework` field (missing means `hms`, so A–D are untouched).
- `applies_when` flags are done (step 1). `not_applicable_reason` in `rag/gapcheck.py` gets a Bokmål sentence per new flag.
- Gap check: the system prompt takes the framework's role ("Du er en nøyaktig personvernrevisor …"); prompt otherwise unchanged.
- Page: a "Personvern" checkbox beside HMS in the source list; handbooks E and F as examples; example scores show when only the example's own framework is chosen.
- `gap_check.py --handbook E` and `evaluate_answers.py --questions testsets/questions-personvern.jsonl` work.

**Step 2 built (Codex Astra 6.3 + Claude, 2026-12-18).** `FRAMEWORKS` in `rag/testsets.py` (name, file, keys, role, label); answer sheets name their framework (missing = `hms`). Gap check takes the role per requirement (HMS prompt text unchanged, byte for byte). `not_applicable_reason` covers `uses_cameras`, `public_body`, `third_country`. `CORE_DOCS` is a dict per framework, matched by `is_core` (doc id or a `prefix*` pattern such as `LOV-2005-06-17-62/§9-*`); `prefer_core` and `core_first` use the union. Page: "Personvern" checkbox, examples E and F labelled "(Personvern)", picking an example ticks only its own framework, and the answer-sheet counts ("Fasit for Personvern · Dekket 16 …") show when only that framework is ticked. `gap_check.py --handbook E|F|all` uses the sheet's framework; `evaluate_answers.py --questions PATH`; `export_demo.py` adds q101–q130 and E, F. `e2e/personvern-page.spec.js` (Playwright, mocks the gap call, no model) passes. 162 tests pass; both check scripts 0 errors. Decisions: (1) D stays out of the page examples (its sheet is for the ISO/tariff lists). (2) Answer-sheet counts show before a run, not only the scores after (Codex). (3) Role chosen per requirement, so a mixed HMS + personvern run works. (4) Claude: picking an example sets the checkboxes to its framework; the public demo banner stays English and now names employee privacy (Codex had translated it). HMS unchanged check, without the model: the law search with the old and new core sets gives the same 8 passages for 99 of 100 HMS questions; q073 (cameras, dev) swaps a 2011 regulation for e-postforskriften § 2, and its reference chunks (aml §§ 9-1, 9-6) stay. Left for step 3: the static demo (`site/`) has not been exported, so it does not show E/F yet.

**Step 3, scores and demo (Claude):** score E on dev and tune the prompt or list wording only on E; then score F and the test questions once, into RESULTS.md. Export E, F and the GDPR questions into `site/`, update the README, TESTING-NOTES lines for the page and the requirement list.

**Step 3 built (Claude, 2026-12-18/19).** Scores in RESULTS.md. E (dev): first role sentence found 5 of 11 gaps (accuracy 0.704); tuned only the Personvern role sentence (check each part of the requirement; a longer limit or wider collection, access or monitoring than the law allows is not met; plans do not count): 8 of 11, accuracy 0.815, no false alarms. F (held out, once): 20 of 20 gaps, precision 0.952, accuracy 0.708 (partials called missing). GDPR questions: dev hit 0.765 / precision 0.667 (nynorsk weak: q119, q120), test once hit 1.000 / precision 0.833, judge 0.778 agrees. Demo re-exported (130 questions, A–C and E–F; HMS gap scores unchanged, HMS answers fresh: dev hit 0.933, test 0.920). README covers both frameworks (title now "Norwegian handbook compliance checker"). `e2e/demo-site.spec.js` checks the static demo. Decisions: (1) Tuning only in the Personvern role sentence, so the HMS prompt stays byte for byte; a longer second wording scored the same and was dropped. (2) pv-24 wording widened to include «andre berettigede interesser ved virksomheten» after the lovdata check; no sheet status changed. (3) The demo shows camera and EEA-transfer facts for privacy examples instead of «Særlig fare». (4) The answer prompt was not tuned for personvern. Left: three E gaps still called covered (pv-05, pv-18, pv-22); nynorsk GDPR answers; not pushed.

**Done when:** all tests pass, both check scripts report 0 errors, RESULTS.md has gap scores for E and F and answer scores for the GDPR questions, and the demo shows them.

**Core laws per framework (Kai, 2026-12-15, VISION):** `CORE_DOCS` in `rag/answer.py` becomes a set per framework. Personvern core: `LOV-2018-06-15-38` (with its `gdpr/` chunks), `FOR-2018-07-02-1107`, `FOR-2018-07-02-1108`, and the chunks `LOV-2005-06-17-62/§9-*` (chunk-level, since the rest of aml is HMS core anyway). The question tab favours the union of both sets in `prefer_core` and `core_first`; the HMS scores must stay the same (rerun dev to check). Part of step 2.

### 12. Trial on a real handbook: Utsira kommune (designed 2026-12-19)

**Goal:** see whether the gap check holds up on a real, long handbook rather than our short synthetic ones. Kai chose Utsira kommune's published personalhåndbok (AMU vedtak 30.11.2020, 65 pages, about 19,400 words; Kvitsøy's 2025 handbook is no longer online).

**Rules:** the PDF and everything derived from it live in `data/real/` (git-ignored): never in the repo, `testsets/`, the demo or the README text. It is held out: run once, no tuning on it. Weaknesses it shows are fixed only if they generalise, and tuned on the dev handbooks (A, B, E).

**Steps:**
1. `scripts/gap_check.py --file PATH --sheet PATH`: read a .pdf/.docx/.md/.txt like the web page does (`split_any`, so a PDF without ids becomes P1, P2, … passages, exactly what a user gets on upload), use the company facts and framework from the sheet, score against it. A sheet entry may give `quotes` (short verbatim snippets) instead of passage ids; the script maps them to the passages that contain them before scoring. Tests on fixtures.
2. Claude reads the handbook and writes two hand answer sheets before any run: `data/real/utsira.hms.json` (29) and `data/real/utsira.personvern.json` (28). Company: Utsira kommune, public body, special danger yes (health and care, technical services), cameras and transfers outside the EEA unknown, so set to true (the requirement is then judged rather than skipped). Employee count from public sources.
3. Run both once with qwen3.5:9b. Compare: status agreement, gaps found, false alarms, whether cited passages hold the quotes, run time on a long document.
4. Write the numbers into RESULTS.md (no quotes from the handbook beyond what is needed), findings into TESTING-NOTES, decide with Kai what (if anything) to fix.

**Check:** step 1 has unittest tests (quote mapping, file reading); no page change, so no Playwright script. Step 3 is the measurement itself.

**Built (Claude, 2026-12-19).** `--file/--sheet/--tag` in `scripts/gap_check.py`, `quote_passages` in `rag/handbooks.py`, 164 tests. Sheets: HMS 4 covered / 20 partial / 5 missing, Personvern 1 / 0 / 27; employees 41 from the handbook's own age table. Results in RESULTS.md: Personvern gap recall 0.963, precision 1.000; HMS gap recall 0.720, precision 0.900, accuracy 0.517, citations wide. Decisions: (1) only text in the handbook counts; a bare pointer to the HMS binder is missing, a pointer with some content partial. (2) The PDF has no headings the splitter knows, so it is cut into 800-character passages, as an upload would be. Left: HMS generosity on long handbooks (partial called covered); a fix would go in the HMS prompt, tuned on A and B, with C and Utsira as checks.

**HMS fix built (Claude, 2026-12-19).** One sentence added to the HMS role in `rag/testsets.py`: cover for only one situation, a bare pointer to another document, or a plan, is partial, not covered. Tuned on A/B (A 1.000 → 0.966, B 0.852 unchanged); C 0.793 → 0.897, Utsira 0.517 → 0.586, gap recall 0.72 → 0.80 (RESULTS.md). Decisions: (1) This ends the «HMS prompt byte for byte» rule from item 11; the test now checks the framework's role, not a fixed string. (2) A stricter «oppfyller ikke kravet» wording was dropped: it turned partials into missing. Demo re-exported and README table updated the same day; `demo-site.spec.js` passes. Left: hms-25 (training plan read as training held) and wide citations on long handbooks.

### 13. Read PDF handbooks by their sections (designed 2026-12-20)

**Why:** on Utsira all three local models score 0.586 on HMS, and 15 of the 35 passages the answer sheet names never reach the model (RESULTS.md 2026-12-20). The PDF text keeps the page header and footer on every page and the table of contents, and numbered section titles («7.1 Prøvetiden») are not seen as headings, so the handbook is cut into blind 800-character pieces that mix contents, page furniture and two sections.

**Change (in `rag/pdf.py` only, so uploads and `gap_check.py --file` both get it):** keep the pages apart, then
1. drop lines that repeat on at least 30 % of the pages (and at least 3): headers and footers; drop lines that are only a page number;
2. drop table-of-contents lines (a run of 5+ dots ending in a page number);
3. turn a numbered title line into a Markdown heading: «7.0 Tittel» level 1, «7.1 Tittel» level 2, «15.6.1 Tittel» level 3; the title starts with a capital letter, is under 80 characters, has no dot run and does not end in «.», «,» or «:».
`split_any` then splits by those headings as it already does for Word files (outline ids 1, 1.1, …, long sections cut at 1,500 characters with the heading kept).

**Check:** unittest tests on small made-up page lists (header removed, contents removed, headings found, sentences and «1)» lists not taken as headings). No page change, so no Playwright script. Measure: passages the Utsira sheet names that reach the model (now 20/35), and Utsira HMS and personvern scores with qwen3.5:9b. A–F are Markdown, so unchanged. Utsira has been looked at, so it is no longer a clean held-out check; say so with the numbers.

**Built (Claude, 2026-12-20).** `clean_pages` in `rag/pdf.py`, tests in `tests/test_pdf.py`, 170 tests pass. Utsira: HMS accuracy unchanged at 0.586 (also with k=12), personvern 0.929 → 0.964 (RESULTS.md). Decisions: (1) Kept although HMS did not move: PDF reports now cite real section names («1.11 Tiltak i tilknytning til Internkontroll / HMS») instead of P40, and page clutter is gone. (2) A bare number counts as a title only with a dot («3. Tittel»); numbered contents lines ending in a page number are dropped even without dots. (3) k stays 8. Left: one sheet quote sits in a section with no body text (hms-13), so it maps to no passage; the HMS ceiling on Utsira is the covered/partial line, not the search or the model.

## Proposal: HR, GDPR and ISO frameworks (2026-12-13, not decided)

ISO and the company's own rules are decided (VISION 2026-12-14) and designed as item 10. HR law, GDPR and drafting are still open.

Raised by Kai after a friend at an IT services company asked about ISO compliance for HR. Needs Kai's decision in VISION.md before any of it is built. Start after item 8.

- **One engine, swappable frameworks.** Ingest, retrieval, gap check, cited answers and scoring stay as they are. A framework is a requirement list plus its source text and test sets; today's HMS list is the first. The page lets you pick the framework. No new project.
- **HR handbook against the law (first, free data).** Arbeidsmiljøloven is largely an HR law (working hours, hiring, notice, leave, equal treatment, whistleblowing). Build an HR requirement list from it and from likestillings- og diskrimineringsloven and ferieloven, plus one or two fictional personnel handbooks with answer sheets. It can go in the public demo like the HMS one.
- **GDPR in HR (free data).** Personopplysningsloven with the GDPR text (on Lovdata) gives requirements for employee data: legal basis, information to employees, access, storage time, camera surveillance and email access (with the regulation on employer access to email). Same engine, own requirement list and test handbook.
- **ISO (customer's own copy).** ISO 30201 (HR management system), ISO 45001/45003 (work environment, psychosocial risk), ISO/IEC 27001/27701 (security, privacy). ISO text is copyrighted and sold by Standard Norge, so it never goes in the repo or the demo: a customer loads their licensed copy and runs locally. Our requirement lists may give clause numbers and our own summaries only after the copyright question is checked. Gemini's list of HR standards (some years unverified) is a starting point.
- **Drafting fixes for gaps.** For each `missing` or `partial` finding, the model drafts handbook text that would meet the requirement, quoting the law it rests on. Marked as a draft to be checked, not legal advice. Scored on the test handbooks: does the gap check judge the drafted text as `covered`?
- **Decided 2026-12-14:** GDPR comes first (VISION). Designed as item 11 (2026-12-15).
- **Open questions for Kai:** whether ISO is worth it before someone with a licensed copy wants it; whether the page needs English beside Bokmål (the docs and code are already English).

## Later ideas (not scheduled)

- Sharper gap-check reasons: name the concrete conflict («30 dager er lengre enn én uke»), not «mangler klausulen». Kai, 2026-12-19: vague reasons frustrate in compliance work; wait, easy to add later. Tune on dev handbooks only.
- Show the version of the law in force on a given date.
- Finanstilsynet circulars, Arbeidstilsynet guidance and other sources beyond Lovdata.
- A company's own documents, with each user seeing only what they have access to.
- Teams/Slack bot.
- Deployment on Norwegian or EU hosting.
- (Kai's friend, 2026-12-13) Watch mode: the system checks new or changed documents on its own and warns about possible breaches.
- (Kai's friend, 2026-12-13) Bring your own model: the company plugs in the model it already uses (Copilot, Claude, GPT on EU hosting) instead of the local one. Personal data needs Norwegian or at least EU hosting. The model is already swappable in `rag/llm.py`.
- (Kai's friend, 2026-12-13) Rules from the company's own web pages (intranet, sites), not just files.
