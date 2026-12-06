# Plan

## Done

- 2026-12-06: Project set up (docs, git).
- 2026-12-06: Item 1, laws split into citable pieces (details under item 1).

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

### 2. Test sets (designed after item 1)

- **Questions:** about 100 questions with the correct paragraphs and short reference answers. They cover Bokmål, Nynorsk and English, plus questions the law does not answer, where the right response is "not covered".
- **Gap check:** 2–3 made-up HMS handbooks (clearly labelled synthetic). Each has a known answer sheet saying, for every requirement in internkontrollforskriften § 5 and selected parts of arbeidsmiljøloven, whether the handbook covers it, partly covers it or misses it.

Both are written before retrieval is built, so every choice can be measured.

### 3. Requirement list (designed after item 2)

Turn the chosen paragraphs into a list of individual, checkable requirements, each with its citation. Example: "Arbeidsgiver skal kartlegge farer og problemer…" → internkontrollforskriften § 5 andre ledd nr. 6. The first version can be hand-curated for the HMS scope; automatic extraction comes after we have scores to compare against.

### 4. Retrieval with scores (designed after item 3)

Compare keyword search (BM25), Norwegian embeddings and a hybrid of both, and report hit rate and MRR on both test sets. Needs Kai's approval for any new library or model download.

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
