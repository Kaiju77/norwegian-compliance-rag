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
