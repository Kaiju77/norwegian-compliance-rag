# Norwegian compliance assistant (RAG)

Read `docs/VISION.md`, `docs/PLAN.md` and `docs/HANDOFF.md` first.

## Run and test

- Test: `python -m unittest`
- Local web page: `python scripts/serve.py` (optional `--port 8765 --model qwen3.5:9b`). Run in the checkout with `data/chunks.jsonl`, `data/emb_bge_m3/`, cached bge-m3 and Ollama running with the model installed. Wait for `http://127.0.0.1:8765/`. Ctrl+C stops the server and clears uploaded handbooks and reports.
- Build the chunk file: `python scripts/download_lovdata.py; python scripts/build_chunks.py`

## Layout

| Path | What it is | Rule of thumb |
|---|---|---|
| `rag/` | The library: ingest, retrieval, gap check, answering | No calls to outside services; the local model server (Ollama) is reached only through `rag/llm.py`, and everything else gets a `complete_json` callable. Scripts do the I/O |
| `scripts/` | Command-line entry points | Thin wrappers around `rag/` |
| `web/` | Local Bokmål page | Static files served by `rag/web.py`. Use text nodes for model and file content |
| `tests/` | unittest tests; `tests/fixtures/` holds small sample law files | Every module gets tests on fixtures, never on the full dataset |
| `testsets/` | Hand-made test questions, three synthetic handbooks and their answer sheets | Committed to git, cannot be rebuilt. Never tune to the `test` split. Check with `python scripts/check_testsets.py` |
| `data/` | Downloaded and generated data | Git-ignored; can always be rebuilt from the scripts |
| `docs/` | Vision, plan, handoff, testing notes | Keep them current |

## Conventions

- Python 3.12, standard library first. A new dependency needs Kai's approval. Approved packages: numpy, and `sentence-transformers` (with its torch, CPU only) for embeddings; only `rag/embed.py` imports it. `pypdf` (pure Python) for reading uploaded PDF files (Kai, 2026-12-14); only `rag/pdf.py` imports it. The models NbAiLab/nb-sbert-base and BAAI/bge-m3 are downloaded into the Hugging Face cache (`~/.cache/huggingface`), not into the project.
- Every answer the system gives must be traceable to chunk ids. Keep citation metadata intact through every step.
- Code and identifiers are in English, while user-facing text and test questions may be in Norwegian.
- Keep commits small, with messages that say what changed for the user.

## Things that have bitten us

- `codex exec` runs read-only: it can check but can't write TESTING-NOTES or temporary files (4 tests error there for that reason only). Copy its findings in by hand, and check anything it couldn't open, such as lovdata.no links.
- Embedding builds take hours on CPU (bge-m3 about 11 h). Run them in a Terminal tab, not as a background task, so they survive `/clear`.

- `codex exec` started from a background shell waits on stdin forever: add `< /dev/null`. In a git worktree its sandbox can't write the shared git index, so it leaves its commits in a `.bundle` file; fetch it and `git reset` the branch to it.

- Codex's sandbox can't start a browser (2026-12-14), so it can't do page play-throughs. Claude's built-in browser can: it blocks cross-origin fetches, so to upload test files, serve them from a small proxy that passes everything else to the app and rewrites the Origin header (the app refuses other origins).

## Ask Kai before

- Changing a decision in VISION.md
- Adding a dependency or an external service (including language model APIs and model downloads)
- Anything that costs money
- Exposing anything to the internet (public demo, hosting)
- Deleting user data
- Choosing the answering language model
