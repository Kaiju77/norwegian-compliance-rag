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

## 2026-12-12 - Gap check and answering (item 5), qwen3.5:9b through Ollama

Model: qwen3.5:9b (Q4, Intel Arc B580 via Vulkan, thinking off, temperature 0, num_ctx 8192). Gap check: hybrid-bge-m3 passage search, top 8 shown. Answering: bge-m3 law search, top 8 chunks shown. First-pass prompts for the gap check were not tuned (A scored 100% on the first run). Answer prompt was changed twice on dev (see PLAN item 5).

Gap check against the answer sheets (applicable requirements only; gap = partial or missing):

| handbook | n | accuracy | gap recall | gap precision | passage precision | passage recall | errors | time |
|---|---|---|---|---|---|---|---|---|
| A (tuned on) | 29 | 1.000 | 1.000 (7/7) | 1.000 | 0.806 | 0.853 | 0 | 619 s* |
| B (tuned on) | 27 | 0.852 | 1.000 (23/23) | 0.920 | 0.867 | 0.765 | 0 | 115 s |
| C (held out, never tuned) | 29 | 0.793 | 0.778 (7/9) | 0.700 | 0.806 | 0.935 | 0 | 130 s |

*A ran while another model trial shared the GPU; alone it is about 2 minutes per handbook (about 1.5 s per requirement).

Confusion (gold row, predicted column: covered / partial / missing):

| | A | B | C |
|---|---|---|---|
| gold covered | 22 / 0 / 0 | 2 / 2 / 0 | 17 / 2 / 1 |
| gold partial | 0 / 7 / 0 | 0 / 9 / 1 | 2 / 6 / 0 |
| gold missing | - | 0 / 1 / 12 | 0 / 1 / 0 |

Reading: no gap on A or B is missed; on held-out C two of the nine gaps are called covered, which is the error that matters for a compliance tool.

Answers to law questions, `dev` split (70 questions: 60 answerable, 10 not_covered):

| group | n | not_covered precision | not_covered recall | citation hit | citation precision |
|---|---|---|---|---|---|
| all | 70 | 0.750 | 0.900 | 0.767 | 0.384 |
| nb | 42 | 1.000 | 0.833 | 0.833 | 0.381 |
| nn | 14 | 0.667 | 1.000 | 0.667 | 0.400 |
| en | 14 | 0.500 | 1.000 | 0.667 | 0.381 |

Run time 458 s for 70 questions (6.5 s each). Citation hit = a cited id (without `#n`) is in `relevant_ids`; the ceiling is bge-m3 hit@8 on these questions (about 0.8). Citation precision counts every cited chunk, and the model often cites a related chunk besides the right one. `test` run once at the end (2026-12-12, 30 questions, 198 s, final prompt, no tuning after):

| group | n | answerable | not_covered precision | not_covered recall | citation hit | citation precision |
|---|---|---|---|---|---|---|
| test all | 30 | 25 | 1.000 | 1.000 | 0.880 | 0.490 |
| test nb | 18 | 15 | 1.000 | 1.000 | 0.933 | 0.517 |
| test nn | 6 | 5 | 1.000 | 1.000 | 1.000 | 0.667 |
| test en | 6 | 5 | 1.000 | 1.000 | 0.600 | 0.273 |

Prompt iterations on dev (answers): first prompt: not_covered precision 0.455 / recall 1.000, citation hit 0.700, citation precision 0.259 (it refused 12 answerable questions and cited many chunks). Final prompt (cite only 2-3 chunks, ids without brackets): the table above.

## 2026-12-12 - Fixes after testing (item 5), qwen3.5:9b

Answers, `dev` (same 70 questions; test not run again). New: the answer prompt ends with a language line chosen by `rag/language.py`; rules against presenting sector rules as general and for keeping conditions; nynorsk and English questions are also searched with a Bokmål rewrite made by the model (fused by RRF). Language match = the answer's detected language equals the question's.

| group | n | not_covered precision | not_covered recall | citation hit | citation precision | language match (before) |
|---|---|---|---|---|---|---|
| all | 70 | 0.900 (0.750) | 0.900 | 0.800 (0.767) | 0.388 (0.384) | 1.000 (0.714) |
| nb | 42 | 1.000 | 0.833 | 0.833 | 0.402 | 1.000 (0.952) |
| nn | 14 | 1.000 (0.667) | 1.000 | 0.833 (0.667) | 0.379 | 1.000 (0.429) |
| en | 14 | 0.667 (0.500) | 1.000 | 0.667 | 0.348 | 1.000 (0.286) |

Run time 589 s (8.4 s per question; the rewrite adds a call for nn/en). The rewrite helped nynorsk; English citation hit did not move. Citation precision is still low: the model still cites sector paragraphs (skipsarbeidsloven, household-work regulation) beside the general one.

Gap check: two stricter prompt rules (cite every helping passage; `covered` only if the duty is met in general) were tried on B and lowered accuracy (0.704, then 0.778 with the first rule removed), so the prompt is unchanged. A and B rerun with the final code: same scores as before (A 1.000, B 0.852). `not_applicable` findings now carry a reason. C was not rerun (prompt unchanged).

## 2026-12-12 - Core-law preference (VISION 2026-12-12), qwen3.5:9b

Law search keeps 3 of the 8 places for the best chunks from arbeidsmiljøloven and internkontrollforskriften (from the top 50, search order kept). Measured first on dev search alone (answerable questions, original question only, hit@8): none 49/60; reserve 1/2/3/4 places 54/57/59/59; score bonus 0.01/0.02/0.05/0.08 → 51/57/58/59. Reserve 3 chosen: best hit with about 3 core chunks per 8, leaving 5 places for other laws.

Answers, `dev` (70 questions; test not run again), with one prompt rule added (questions about another country or one company are not covered by the sources):

| group | n | not_covered precision | not_covered recall | citation hit | citation precision | language match |
|---|---|---|---|---|---|---|
| all | 70 | 1.000 | 0.900 | 0.933 | 0.492 | 1.000 |
| nb | 42 | 1.000 | 0.833 | 0.944 | 0.494 | 1.000 |
| nn | 14 | 1.000 | 1.000 | 0.917 | 0.520 | 1.000 |
| en | 14 | 1.000 | 1.000 | 0.917 | 0.458 | 1.000 |

Before this step: 0.900 / 0.900 / 0.800 / 0.388. Without the new prompt rule, core places alone gave citation hit 0.900 but answered the Denmark holiday question from Norwegian law. Run time 584 s.

**Caveat:** every relevant id in the dev and test questions is in these two documents (the test set was built on them, VISION 2026-12-11), so these scores reward the preference more than questions about other laws would. Questions outside the core laws still get 5 of 8 places.

## 2026-12-13 - Demo export (item 7), qwen3.5:9b, final code

`scripts/export_demo.py`, all 100 questions and handbooks A, B, C. Gap check: A 1.000, B 0.852, C 0.793 accuracy, gap recall 1.000 / 1.000 / 0.778, the same as before. Dev answers: the same scores as the 12 December run (hit 0.933, precision 0.492). Test answers, first run with the final code:

| split | n | citation hit | citation precision | not_covered precision |
|---|---:|---:|---:|---:|
| test | 30 | 0.920 | 0.463 | 1.000 |
| test nb | 18 | 0.867 | 0.467 | 1.000 |
| test nn | 6 | 1.000 | 0.545 | 1.000 |
| test en | 6 | 1.000 | 0.385 | 1.000 |

English test hits went from 3/5 to 5/5 after the Bokmål rewrite; nothing was tuned on test.

## 2026-12-13 - Core laws first (item 8), qwen3.5:9b

When an answer cites arbeidsmiljøloven or internkontrollforskriften, other cited laws move to "Se også" and are not counted (VISION 2026-12-13). Every dev and test reference is a core law, so part of the precision gain is built into the test set. The prompt also says an exception applies only to its own ledd. The judge is the same local model comparing each answer with the reference: a rough score for comparing runs.

| run | n | citation hit | citation precision | not_covered precision | language match | judge agrees / partial / contradicts |
|---|---:|---:|---:|---:|---:|---|
| dev, before | 70 | 0.933 | 0.492 | 1.000 | 1.000 | 0.667 / 0.300 / 0.033 |
| dev, quoted claims (dropped) | 70 | 0.867 | 0.526 | 0.900 | 0.971 | 0.525 / 0.441 / 0.034 |
| dev, core first | 70 | 0.950 | 0.790 | 1.000 | 1.000 | 0.633 / 0.317 / 0.050 |
| test, before (demo export) | 30 | 0.920 | 0.463 | 1.000 | — | 0.760 / 0.240 / 0.000 |
| test, core first | 30 | 0.880 | 0.727 | 1.000 | 1.000 | 0.760 / 0.240 / 0.000 |

Test by language (core first): nb hit 0.867 / precision 0.778, nn 1.000 / 0.750, en 0.800 / 0.571. One test hit was lost (q092 now cites only § 11-4, not § 10-11). q081 (dev) still says the 3–6 month notice periods can be shortened by agreement; the ledd rule did not fix it and the judge rated it only `partial`.

## 2026-12-14 - Ledd check (item 9), qwen3.5:9b

After answering, a second model call looks for one error only: an exception or condition from one ledd attached to a rule in another. It may only strike words; code refuses a rewrite that adds or changes words, and a failed call keeps the answer. Scored on the stored answers of the core-first runs, so hit, precision and language match are unchanged and only the judge can move. The prompt was tuned on dev only (a broad first version rewrote 48 of 60 dev answers and was dropped).

| run | answers changed | judge agrees / partial / contradicts, before | after |
|---|---|---|---|
| dev (replayed with the delete-only rule) | 3 of 60 | 0.633 / 0.317 / 0.050 | 0.667 / 0.283 / 0.050 |
| test (one run) | 2 of 25 | 0.760 / 0.240 / 0.000 | 0.800 / 0.200 / 0.000 |

q081 (dev) loses "These periods apply unless a shorter notice period has been agreed in writing" and is now judged `agrees`. Test: q068 (nynorsk) loses a condition from another ledd (`partial` → `agrees`), q092 loses a sector sentence. Seven test rewrites were refused (four added words, three broken replies) and kept their answer. The dev replay used the prompt before its last wording change ("only strike words"); the test run used the final prompt. The check adds one model call per cited answer (about a minute on the Arc B580).

Demo re-export with the ledd check (2026-12-14, fresh answers to all 100 questions): dev hit 0.950, precision 0.812; test hit 0.920, precision 0.758; not_covered precision 1.000 on both. Gap scores for A, B, C are unchanged. The differences from the table above come from new answers (the model is not deterministic), not from the check, which never changes sources. q081 in the demo no longer carries the "shorter by agreement" exception.

## 2026-12-14 - Own rule documents (item 10), qwen3.5:9b

`python scripts/evaluate_rules.py --doc <doc>`. Extraction is scored against the hand list (a hand requirement counts as found when an extracted one has the same clause and an overlapping quote, one-to-one); the gap check on handbook D is run with the extracted list and with the hand list, against `D.answers.json`.

| Document | Split | Hand | Extracted | Recall | Precision | Unquoted | D status, extracted list | D status, hand list |
|---|---|---|---|---|---|---|---|---|
| iso-standin, first prompt | dev | 24 | 14 | 0.375 | 0.643 | 0 | 8/24 | 21/24 |
| iso-standin, final | dev | 24 | 28 | 0.958 | 0.821 | 0 | 18/24 (0.78 of matched) | 21/24 |
| tariff-standin, final | test | 17 | 11 | 0.588 | 0.909 | 0 | 10/17 (1.00 of matched) | 15/17 |

Tuning on dev: the first prompt returned empty lists for plain «skal» clauses addressed to top management, new staff or a job, and for any clause that also held a «bør» sentence or a MERKNAD. The final prompt names those cases, and code hides notes and pure recommendations from the model (quotes are still checked against the full clause). Unmatched extractions on dev are mostly duties split finer than the hand list. Test recall is much lower than dev: the tariff text has a different style; it was not inspected, per the test-split rule.

## 2026-12-18 - Personvern for ansattdata (item 11), qwen3.5:9b

Second framework: 28 requirements (`requirements/personvern.json`), handbook E (dev, Bokmål, 80 staff, cameras, US cloud HR) and F (held out, nynorsk, 25 staff, thin), 30 questions q101–q130 (20 dev / 10 test). Same engine, models and settings as HMS; only the gap check's role sentence differs. The HMS prompt is unchanged byte for byte, so the HMS scores above stand.

Gap check against the answer sheets (applicable requirements only; gap = partial or missing):

| handbook | n | accuracy | gap recall | gap precision | passage precision | passage recall | errors |
|---|---|---|---|---|---|---|---|
| E, first role sentence (dev) | 27 | 0.704 | 0.455 (5/11) | 1.000 | 0.846 | 0.957 | 0 |
| E, tuned role sentence (dev) | 27 | 0.815 | 0.727 (8/11) | 1.000 | 0.840 | 0.913 | 0 |
| F (held out, run once) | 24 | 0.708 | 1.000 (20/20) | 0.952 | 1.000 | 0.333 | 0 |

Confusion (gold row, predicted column: covered / partial / missing):

| | E first | E tuned | F |
|---|---|---|---|
| gold covered | 16 / 0 / 0 | 16 / 0 / 0 | 3 / 0 / 1 |
| gold partial | 4 / 2 / 0 | 2 / 3 / 1 | 0 / 1 / 5 |
| gold missing | 2 / 2 / 1 | 1 / 1 / 3 | 0 / 1 / 13 |

Tuning on E only: the first role sentence let the model call a requirement covered when one part was met (data processor agreement with the payroll firm but not the HR system, breach log without the 72 hours, evaluation of control measures) and accept a 30-day camera retention against one week. The tuned sentence tells it to check each part of «Hva håndboka må vise», that a longer time limit or wider collection, access or monitoring than the law allows does not meet the requirement, and that plans do not count. A longer second wording (each part joined by «og», "all cases") scored the same and was dropped. Still called covered on E: pv-05 (job seekers fill in a health form with sick leave history, judged needed for the job), pv-18 (DPIA done for the cameras, no rule for other high-risk systems), pv-22 (no regular evaluation with the union representatives). On F every gap is flagged; the misses are severity (five partials called missing) and one covered requirement called missing. Passage recall on F is low because a thin handbook gives few passages and the model cites none when it calls a requirement missing.

Answers to the GDPR questions (`evaluate_answers.py --questions testsets/questions-personvern.jsonl --judge`). The answer prompt was not changed for personvern.

| run | n | answerable | citation hit | citation precision | not_covered precision | not_covered recall | language match | judge agrees / partial / contradicts |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| dev | 20 | 17 | 0.765 | 0.667 | 0.750 | 1.000 | 1.000 | 0.688 / 0.188 / 0.125 |
| dev nb | 14 | 12 | 0.833 | 0.786 | 1.000 | 1.000 | 1.000 | |
| dev nn | 4 | 3 | 0.333 | 0.250 | 0.500 | 1.000 | 1.000 | |
| dev en | 2 | 2 | 1.000 | 0.667 | — | — | 1.000 | |
| test (held out, run once) | 10 | 9 | 1.000 | 0.833 | 1.000 | 1.000 | 1.000 | 0.778 / 0.111 / 0.111 |

Dev misses: q119 (nynorsk) cites three unrelated regulations, q120 (nynorsk) is refused as not covered. Run time about 50 s per question with the ledd check and the judge. The sets are small (10 test questions), so one answer moves a score by 0.1.

Demo re-export (2026-12-19, fresh answers to all 130 questions): gap scores for A, B, C, E, F are the same as above. HMS answers: dev hit 0.933 / precision 0.810, test 0.920 / 0.758. GDPR answers: dev 0.765 / 0.667, test 1.000 / 0.769 (one more extra citation than the scored run).

## 2026-12-19 - Real handbook trial (item 12), qwen3.5:9b, held out, run once

Utsira kommune's published personalhåndbok (2020, 65 pages, about 19,400 words, PDF read as an upload: 227 passages P1…P227). Hand sheets by Claude, written before the run, kept in `data/real/` (not in git). 41 employees, public body; cameras and EEA transfers unknown, set true. Only text in the handbook counts: much of its HMS work lives in a separate HMS binder it points to.

| Framework | Sheet (covered / partial / missing) | Accuracy | Gap recall | Gap precision | Passage precision / recall | Time |
|---|---|---|---|---|---|---|
| HMS | 4 / 20 / 5 | 0.517 | 0.720 (18 of 25) | 0.900 | 0.232 / 0.457 | 257 s |
| Personvern | 1 / 0 / 27 | 0.929 | 0.963 (26 of 27) | 1.000 | 1.000 / 1.000 | 218 s |

HMS misses: 7 sheet gaps called covered (hms-01, 02, 06, 12, 20, 23, 25). Three are close calls in the sheet (06/12: risk assessment is described in depth, but only for reorganisations; 23: whistleblowing has who and protection but no handling steps). Clear errors: hms-25 reads a line in the training plan as HMS courses held for leaders; hms-02 takes general training as HMS training. Strict the other way: hms-24 and hms-28 called partial for not saying the occupational health service is approved or the safety delegate elected. Citations are wide (precision 0.23): a long handbook gives many loosely related passages. Personvern: the handbook says almost nothing on privacy and the tool says so; one false «covered» (pv-03 takes «the rules build on the Hovedavtale and aml.» as a legal basis for processing).

## 2026-12-19 - HMS role sentence: partial for one-case cover (after item 12), qwen3.5:9b

One sentence added to the HMS role (the shared output text unchanged): «Hvis utdragene dekker kravet bare for én situasjon (for eksempel omorganisering), bare viser til et annet dokument, eller bare sier at noe er planlagt, er svaret partial, ikke covered.» Tuned on A and B only. A first, stricter wording («... oppfyller ikke kravet») pushed partials to missing (A 0.793, B 0.519) and was dropped.

| handbook | accuracy before → after | gap recall before → after | gap precision before → after |
|---|---|---|---|
| A (dev) | 1.000 → 0.966 | 1.000 → 0.857 (6/7) | 1.000 → 1.000 |
| B (dev) | 0.852 → 0.852 | 1.000 → 1.000 | 0.920 → 0.885 |
| C (held out) | 0.793 → 0.897 | 0.778 → 0.889 (8/9) | 0.700 → 0.889 |
| Utsira (real, 2nd run) | 0.517 → 0.586 | 0.720 → 0.800 (20/25) | 0.900 → 0.952 |

A's lost gap is hms-07 (documentation; no written action plan), a borderline call. Utsira still called covered: hms-01, 02, 20, 23, 25 (hms-25: training-plan line read as courses held). hms-06 and hms-12 (risk assessment only for reorganisations) are now partial, as the sheet says. Citations still wide (precision 0.22). C and Utsira had been run before, so they are no longer untouched checks.

## 2026-12-20 - Bigger local models: gemma4:12b and ministral-3:14b against qwen3.5:9b

Same prompts, settings (k=8, temperature 0, num_ctx 8192) and answer sheets; only `--model` changes. The prompts were tuned with qwen on A, B and E, which favours qwen there; C, F and Utsira are the fairer comparison.

| handbook | qwen3.5:9b acc / recall / prec | gemma4:12b | ministral-3:14b |
|---|---|---|---|
| A (dev) | 0.966 / 0.857 / 1.000 | 0.862 / 1.000 / 0.700 | 0.897 / 0.857 / 0.857 |
| B (dev) | 0.852 / 1.000 / 0.885 | 0.852 / 1.000 / 0.920 | 0.815 / 1.000 / 0.852 |
| C (held out) | 0.897 / 0.889 / 0.889 | 0.724 / 0.667 / 0.545 | 0.690 / 1.000 / 0.529 |
| E (dev, personvern) | 0.815 / 0.727 / 1.000 | 0.926 / 1.000 / 0.917 | 0.741 / 1.000 / 0.786 |
| F (held out, personvern) | 0.708 / 1.000 / 0.952 | 0.750 / 1.000 / 0.952 | 0.625 / 1.000 / 0.870 |
| Utsira HMS (real) | 0.586 / 0.800 / 0.952 | 0.586 / 0.880 / 0.880 | 0.586 / 0.960 / 0.857 |
| Utsira personvern (real) | 0.929 / 0.963 / 1.000 | 0.929 / 1.000 / 1.000 | 0.714 / 1.000 / 0.964 |

Neither bigger model is better overall. Both are more cautious (higher gap recall, lower precision) and both drop sharply on C. gemma is best on the personvern handbooks but 2–6× slower on HMS (A 890 s against 144 s; its C run took 10 h for an unknown reason, probably the PC being busy or asleep). ministral is fast but over-strict on personvern. qwen3.5:9b stays.

Utsira HMS stays at 0.586 with all three, and six errors are shared by all three: hms-04, 10, 27 (sheet partial, all say missing), hms-19, 25 (sheet missing, all say partial) and hms-28 (sheet covered, all say partial). Passage recall on Utsira is only 0.43–0.49 for all three. So the limit on the long real handbook is not the model: either the handbook search misses the right passages, or those sheet calls are debatable. Next: look at what the search returns for those six.

## 2026-12-20 - PDF read by sections (item 13), qwen3.5:9b, Utsira only

The PDF reader now drops page headers/footers, page numbers and contents lines, and turns numbered titles into headings, so a PDF is split by section (174 passages with real section names instead of 227 blind 800-character pieces). A–F are Markdown and unaffected.

| run | accuracy | gap recall | gap precision | passages named by the sheet within the top 8 |
|---|---|---|---|---|
| Utsira HMS, old reading | 0.586 | 0.800 | 0.952 | 20 / 35 |
| Utsira HMS, by sections | 0.586 | 0.800 | 0.909 | 18 / 32 |
| Utsira HMS, by sections, k=12 | 0.586 | 0.800 | 0.909 | – |
| Utsira personvern, old reading | 0.929 | 0.963 | 1.000 | |
| Utsira personvern, by sections | 0.964 | 1.000 | 0.964 | |

HMS is unchanged and 12 passages do not help. The passages the search misses are thin mentions («Skadestatistikker» in a list, a general aim sentence) that rank 9th to 58th however the text is cut. With three models, two readings and two k values all at 0.586, the remaining HMS errors are the covered/partial line on a long, vaguely worded handbook, judged against one hand-made sheet: hms-01, 02, 06, 07, 12 called covered (sheet partial), hms-16, 19, 22, 25 called partial (sheet missing), hms-24, 28 partial (sheet covered). Several are close calls. Gap finding (recall 0.80, precision 0.91–0.95) holds. Personvern: pv-03's false «covered» is gone, but pv-06 (police certificate, covered) is now missed. The by-section runs took 18–20 min against 4 min before, with only 20 % more prompt tokens, so the PC was probably busy; not measured further. Utsira has now been looked at many times and is no longer a clean check.
