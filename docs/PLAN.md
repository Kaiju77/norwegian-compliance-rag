# Plan

## Done

- 2026-12-06: Project set up (docs, git).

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

**Tests:** `tests/fixtures/` holds two small hand-cut sample files: one law in Bokmål with chapters, sub-paragraphs and one repealed paragraph, and one regulation in Nynorsk. The tests check the chunk ids, citations, ledd order, the repealed paragraph being skipped, language detection, and the long-paragraph split.

**Done when:** `python -m unittest` passes, and `build_chunks.py` runs on the real archives with the arbeidsmiljøloven chunks looking right by spot-check (§ 10-6 on overtime is present and correctly cited).

### 2. Norwegian test set (designed after item 1)

About 100 questions with the correct paragraphs and short reference answers. They cover Bokmål, Nynorsk and English, plus questions the law does not answer, where the right response is "not covered". This is written before retrieval is built, so every retrieval choice can be measured.

### 3. Retrieval with scores (designed after item 2)

Compare keyword search (BM25), Norwegian embeddings and a hybrid of both, and report hit rate and MRR on the test set. Needs Kai's approval for any new library or model download.

### 4. Answering with citations (designed after item 3)

Needs Kai's choice of language model first (see VISION "Still open").

### 5. Simple web interface (designed after item 4)

## Later ideas (not scheduled)

- Show the version of the law in force on a given date.
- Finanstilsynet circulars, Arbeidstilsynet guidance and other sources beyond Lovdata.
- A company's own documents, with each user seeing only what they have access to.
- Teams/Slack bot.
- Deployment on Norwegian or EU hosting.
- Public demo and a write-up of the evaluation results for the CV.
