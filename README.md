# Norwegian workplace safety handbook checker

[Explore the static demo](https://kaiju77.github.io/norwegian-compliance-rag/) · [Source code](https://github.com/Kaiju77/norwegian-compliance-rag) · [Full evaluation](docs/RESULTS.md)

A safety officer can ask a chatbot about a rule they already know. A harder question is **which rules did our handbook overlook?** This project checks a handbook against 29 selected requirements from Norway’s Working Environment Act (*arbeidsmiljøloven*) and Internal Control Regulations (*internkontrollforskriften*). HMS is the Norwegian abbreviation for health, environment and safety.

On a held-out fictional handbook, the checker found **7 of 9 known gaps**. It marked the other two as covered. Open a finding to compare the legal text, the handbook passages and the model’s reasoning. Disagreements with the answer sheet are marked *Fasit*. The tool supports manual review and cannot certify compliance or give legal advice.

The demo contains three fictional companies and prepared questions in Bokmål, Nynorsk and English. The local version also accepts your own handbook and new questions.

## How it works

```text
Lovdata archives → citable law chunks
                     ├─ bge-m3 search ← question
                     │    └─ answer with citations ───────────────────────┐
                     └─ selected requirements                             ├─ web page
                          └─ BM25 + bge-m3 handbook search → gap check ───┘
```

**Download.** The ingest script fetches public law and regulation archives from Lovdata. A local copy makes it possible to build the index once and run reviews offline.

**Chunk.** The parser follows document structure and keeps the title, provision, text, stable identifier and Lovdata link together. Long provisions can span numbered parts. The parts retain the parent provision’s identity for scoring.

**Search.** The two tasks use different indexes. For questions, bge-m3 retrieves law text. For English and Nynorsk, the system also searches a Bokmål rewrite and combines the rankings. It reserves up to three of eight places for the two core HMS sources. For handbooks, a hybrid of BM25 keyword search and bge-m3 retrieves passages for each predefined requirement.

**Review or answer.** Company facts determine which requirements apply. The local model (`qwen3.5:9b` through Ollama) judges each applicable requirement as covered, partial or missing. It sees up to eight handbook passages. For questions it sees up to eight law chunks. The code discards citations outside the supplied evidence and treats an answer without valid sources as unsupported.

**Inspect.** The Bokmål page shows the evidence alongside each judgment. The static export stores the same results in JSON, including the model, date and Git revision. It needs no model or application server. Under *Spør om loven*, filter by split and language, then open a question to compare the answer and references.

## Evaluation

The hand-written set contains 100 questions with reference answers and relevant law IDs. It includes direct lookups, everyday wording, questions spanning provisions and 15 questions outside the collection. Development used 70 questions. The remaining 30 were held out and never used for tuning. Each invented handbook has a separate answer sheet recording expected statuses and supporting passage IDs. A and B were used for development and C was held out for the gap check.

### Retrieval

Mean reciprocal rank at 10 rewards finding relevant evidence early. A first-place hit scores 1, second place scores ½ and no hit in ten scores zero. Law retrieval uses only answerable questions. Handbook retrieval uses the same 71 evidence queries for all five methods.

| Method | Law dev (60) | Law test (25) | Handbook passages (71) |
|---|---:|---:|---:|
| BM25 | 0.219 | 0.227 | 0.795 |
| nb-sbert | 0.404 | 0.436 | 0.831 |
| bge-m3 | **0.620** | **0.554** | 0.711 |
| Hybrid nb-sbert | 0.431 | 0.360 | **0.852** |
| Hybrid bge-m3 | 0.447 | 0.382 | 0.832 |

bge-m3 led on development law queries. Both hybrids found relevant handbook evidence in the top ten for every query. Using hybrid bge-m3 for handbooks lets both tasks share one encoder.

### Gap check

A gap means partial or missing coverage. Recall measures how many known gaps were flagged. Accuracy requires the exact status on applicable requirements.

| Handbook | Applicable | Accuracy | Gaps found | Gap recall | Gap precision |
|---|---:|---:|---:|---:|---:|
| A · construction | 29 | 1.000 | 7/7 | 1.000 | 1.000 |
| B · café and catering | 27 | 0.852 | 23/23 | 1.000 | 0.920 |
| C · aquaculture (held out) | 29 | 0.793 | 7/9 | 0.778 | 0.700 |

### Cited answers

Scores are from the [13 December 2026 runs](docs/RESULTS.md), after the change that keeps citations to the core laws. When an answer cites arbeidsmiljøloven or internkontrollforskriften, any other law it cites is shown under "Se også" and is not counted. Every reference in the test sets is a core law, so part of the precision gain comes from the test set itself. The test split was run once and was not tuned on. The demo was re-exported on 14 December with the subsection check described under "Where it fails". The model does not give the same answer twice, so its answers score slightly differently: citation hit 0.950 / precision 0.812 on dev and 0.920 / 0.758 on test, with the same `not_covered` scores.

| Run | Questions | Citation hit | Citation precision | `not_covered` precision | Language match |
|---|---:|---:|---:|---:|---:|
| Dev | 70 | 0.950 | 0.790 | 1.000 | 1.000 |
| Dev Bokmål | 42 | 0.944 | 0.796 | 1.000 | 1.000 |
| Dev Nynorsk | 14 | 1.000 | 0.824 | 1.000 | 1.000 |
| Dev English | 14 | 0.917 | 0.733 | 1.000 | 1.000 |
| Test (held out) | 30 | 0.880 | 0.727 | 1.000 | 1.000 |
| Test Bokmål | 18 | 0.867 | 0.778 | 1.000 | 1.000 |
| Test Nynorsk | 6 | 1.000 | 0.750 | 1.000 | 1.000 |
| Test English | 6 | 0.800 | 0.571 | 1.000 | 1.000 |

Before this change, citation precision was 0.492 on dev and 0.463 on test, with a test hit of 0.920. One test question (q092) lost its hit. A rough correctness check has the same local model compare each answer with the reference. On test it rates 76 % of answers as agreeing, 24 % as partial and none as contradicting. On dev the split is 63 % / 32 % / 5 %.

A **citation hit** means at least one cited provision matches the reference on an answerable question. Citation precision counts the relevant share of all citations on those questions. For out-of-scope questions the demo scores whether the model declined to answer. `not_covered` precision measures how often a refusal was warranted. On the latest dev run, all nine refusals were warranted, but one of ten out-of-scope questions still got an answer.

## Where it fails

- **False reassurance.** Two partially covered requirements in C were marked covered. Three synthetic handbooks provide little evidence about performance on real companies.
- **Extra citations.** About one citation in four still falls outside the reference set, mostly another section of the same law. English answers cite the most extras (0.571 on test).
- **Misplaced exceptions.** In q081 the model carried an exception into another subsection, claiming that three-to-six-month notice periods could be shortened by agreement. A prompt rule did not fix it. A second pass now checks each cited answer against the law text for this one error and may only strike words. Code refuses any rewrite that adds or changes text. It fixed q081 and raised the share of test answers judged as agreeing from 76 % to 80 %. Some rewrites are refused or fail, so the check does not catch every case. A citation hit cannot establish that the interpretation is correct.
- **Mixed language.** Language match compares the detected answer language with the question label. An answer classified as Nynorsk can still contain Bokmål forms.

## Run locally

Use Python 3.12 or newer in a virtual environment. The existing retrieval stack uses NumPy and sentence-transformers with PyTorch. Install Ollama separately and start its local service. The first setup requires internet access for law archives and model weights.

```sh
python -m pip install numpy sentence-transformers pypdf
ollama pull qwen3.5:9b
python scripts/download_lovdata.py
python scripts/build_chunks.py
python scripts/build_embeddings.py --model bge-m3
python scripts/serve.py --port 8765 --model qwen3.5:9b
```

Embedding the corpus took about 11 hours on CPU. The build can resume. Once the index and model are cached, open [the local page](http://127.0.0.1:8765/). Upload a UTF-8 text, Markdown or Word (.docx) file of up to 2 MB. Stop the server with Ctrl+C to clear in-memory uploads and reports.

Run the fixture tests with `python -m unittest`. They do not require the law corpus, model weights or Ollama.

### Build the static demo

From a Git checkout with the same local data and models, run the following commands. The export uses Ollama directly, so the local web app can stay stopped.

```sh
python scripts/export_demo.py --out site --model qwen3.5:9b
python -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open [the local preview](http://127.0.0.1:8000/). The page fetches `./demo.json` over HTTP. For a shorter run, add `--questions-limit 3` to the export command. All three handbooks still run. Rebuild after changing prompts or models.

## Data and licences

Law and regulation text comes from [Lovdata](https://lovdata.no/) under the [Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/en/2.0). The project extracts and splits the text for retrieval and links citations back to Lovdata. The local snapshot can become outdated. Check the current source before relying on a provision.

The companies and handbooks are fictional. The data licence covers the source data. The code is released under the [MIT License](LICENSE).
