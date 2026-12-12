# Retrieval results

Every retrieval change gets a dated block here. Scores come from `python scripts/evaluate_retrieval.py --method <m>`. Tuning is done on `dev` only; `test` is reported, never tuned on.

## 2026-12-11 - BM25 (keyword search), no tuning (k1=1.2, b=0.75)

Law questions (100 questions, 15 `not_covered` left out; hit = chunk id without `#n` is in `relevant_ids`):

| group | n | hit@1 | hit@5 | hit@10 | MRR@10 |
|---|---|---|---|---|---|
| dev all | 60 | 0.117 | 0.383 | 0.450 | 0.219 |
| dev nb | 36 | 0.194 | 0.611 | 0.694 | 0.353 |
| dev nn | 12 | 0.000 | 0.083 | 0.167 | 0.035 |
| dev en | 12 | 0.000 | 0.000 | 0.000 | 0.000 |
| test all | 25 | 0.160 | 0.280 | 0.400 | 0.227 |
| test nb | 15 | 0.267 | 0.467 | 0.600 | 0.370 |
| test nn | 5 | 0.000 | 0.000 | 0.200 | 0.025 |
| test en | 5 | 0.000 | 0.000 | 0.000 | 0.000 |

Requirements to handbook passages (71 requirements with something to find: covered or partial):

| group | n | hit@1 | hit@5 | hit@10 | MRR@10 |
|---|---|---|---|---|---|
| handbook A | 29 | 0.828 | 1.000 | 1.000 | 0.898 |
| handbook B | 14 | 0.643 | 1.000 | 1.000 | 0.756 |
| handbook C | 28 | 0.571 | 0.857 | 0.893 | 0.708 |
| all handbooks | 71 | 0.690 | 0.944 | 0.958 | 0.795 |

Top BM25 score for `not_covered` questions: dev min 10.30 / mean 16.46 / max 24.72 (n=10); test min 11.17 / mean 14.61 / max 19.54 (n=5). For answerable questions (dev + test): min 11.11 / mean 22.60 / max 44.75. The ranges overlap, so a score threshold alone will not separate them (item 5).

Reading: keyword search works on Norwegian bokmål lookups and on matching requirements to handbook text, but is near zero for nynorsk and English questions (the law text is Norwegian). That is the gap embeddings (4b) must close.

## 2026-12-12 - Embeddings (nb-sbert, bge-m3) and hybrids

Same test sets and rules as above. nb-sbert = NbAiLab/nb-sbert-base (73-token windows); bge-m3 = BAAI/bge-m3 (510-token windows); a chunk scores by its best window. Hybrid = reciprocal rank fusion (k=60) of BM25 and the embedding method, equal weight.

Law questions, MRR@10 / hit@10:

| group | n | BM25 | nb-sbert | bge-m3 | hybrid-nb-sbert | hybrid-bge-m3 |
|---|---|---|---|---|---|---|
| dev all | 60 | 0.219 / 0.450 | 0.404 / 0.767 | **0.620 / 0.833** | 0.431 / 0.750 | 0.447 / 0.750 |
| dev nb | 36 | 0.353 / 0.694 | 0.441 / 0.833 | **0.716 / 0.944** | 0.539 / 0.861 | 0.566 / 0.833 |
| dev nn | 12 | 0.035 / 0.167 | **0.468 / 0.833** | 0.458 / 0.667 | 0.432 / 0.750 | 0.325 / 0.667 |
| dev en | 12 | 0.000 / 0.000 | 0.227 / 0.500 | **0.493 / 0.667** | 0.108 / 0.417 | 0.215 / 0.583 |
| test all | 25 | 0.227 / 0.400 | 0.436 / 0.840 | 0.554 / 0.920 | 0.360 / 0.600 | 0.382 / 0.640 |
| test nb | 15 | 0.370 / 0.600 | 0.462 / 0.867 | 0.664 / 1.000 | 0.536 / 0.733 | 0.542 / 0.867 |
| test nn | 5 | 0.025 / 0.200 | 0.567 / 1.000 | 0.617 / 1.000 | 0.095 / 0.400 | 0.233 / 0.400 |
| test en | 5 | 0.000 / 0.000 | 0.225 / 0.600 | 0.162 / 0.600 | 0.100 / 0.400 | 0.050 / 0.200 |

Hybrid weight tuning on dev (embedding weight, BM25 = 1), MRR@10: hybrid-bge-m3 0.304 (0.25) … 0.447 (1) … 0.571 (3); hybrid-nb-sbert 0.326 (0.25) … 0.431 (1) … 0.468 (3). The more weight BM25 loses, the better; no weight beats bge-m3 alone (0.620), so for law questions BM25 only adds noise.

Requirements to handbook passages (71), MRR@10 / hit@1 / hit@5 / hit@10:

| method | all handbooks | B (cafe, smallest) |
|---|---|---|
| BM25 | 0.795 / 0.690 / 0.944 / 0.958 | 0.756 / 0.643 / 1.000 / 1.000 |
| nb-sbert | 0.831 / 0.761 / 0.915 / 0.972 | 0.590 / 0.429 / 0.786 / 0.929 |
| bge-m3 | 0.711 / 0.521 / 0.958 / 0.986 | 0.362 / 0.143 / 0.786 / 0.929 |
| hybrid-nb-sbert | **0.852** / 0.761 / 0.958 / 1.000 | 0.869 / 0.786 / 1.000 / 1.000 |
| hybrid-bge-m3 | 0.832 / 0.732 / 0.958 / **1.000** | 0.785 / 0.714 / 1.000 / 1.000 |

The handbook set has no dev/test split (it is small and was not tuned on; only five fixed methods were compared).

Top score for `not_covered` questions with bge-m3: max 0.63; answerable questions: min 0.54. The ranges still overlap, so "not covered" must be judged in item 5, not by a score cut-off alone.

**Choice for item 5 (from dev scores):** law search uses **bge-m3 alone**. Handbook passage search uses **hybrid-bge-m3** (equal weight): it finds every passage within the top 10 and needs only the one embedding model. Weak spot: English questions (dev hit@10 0.667).
