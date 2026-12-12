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

### 6. Simple web interface (designed after item 5)

Upload a handbook, get a gap report, and click any finding to see both the § and the handbook passage. A question box is included too.

## Later ideas (not scheduled)

- Show the version of the law in force on a given date.
- Finanstilsynet circulars, Arbeidstilsynet guidance and other sources beyond Lovdata.
- A company's own documents, with each user seeing only what they have access to.
- Teams/Slack bot.
- Deployment on Norwegian or EU hosting.
- Public demo and a write-up of the evaluation results for the CV.
