"""Run the local handbook and law interface."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT))

from rag.embed import EmbeddingIndex, SbertEncoder
from rag.gapcheck import handbook_searcher
from rag.llm import OllamaChat
from rag.requirements import framework_requirements
from rag.testsets import EXAMPLES, FRAMEWORKS, load_answer_sheet
from rag.web import App, Handler, HOST, PORT, LocalServer


def load_app(model):
    os.environ["HF_HUB_OFFLINE"] = "1"
    with (DATA / "chunks.jsonl").open(encoding="utf-8") as stream:
        chunks = {c["id"]: c for c in map(json.loads, stream)}
    requirements = [req for name in FRAMEWORKS for req in framework_requirements(ROOT, name)]
    folder = ROOT / "testsets/handbooks"
    examples = {hid: ((folder / f"{hid}.md").read_text(encoding="utf-8"),
                      load_answer_sheet(folder / f"{hid}.answers.json")) for hid in EXAMPLES}
    encoder = SbertEncoder("bge-m3")
    searcher = EmbeddingIndex.load(DATA / "emb_bge_m3", encoder)
    chat = OllamaChat(model, url="http://127.0.0.1:11434")
    try:
        chat.complete_json("Svar med JSON.", 'Svar med {"ok": true}.')
    except (OSError, ValueError):
        raise SystemExit("Fikk ikke svar fra Ollama. Kontroller at Ollama kjører og modellen er installert.")
    return App(chunks, requirements, examples, searcher, lambda p: handbook_searcher(encoder, p),
               chat.complete_json, model, lambda: (chat.prompt_tokens, chat.output_tokens))


def main():
    parser = argparse.ArgumentParser(description="Start den lokale HMS-siden.")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--model", default="qwen3.5:9b")
    args = parser.parse_args()
    try:
        server = LocalServer((HOST, args.port), Handler)
    except OSError:
        raise SystemExit(f"Port {args.port} er opptatt av et annet program. Velg en annen med --port.")
    try:
        app = load_app(args.model)
    except OSError:
        server.server_close()
        raise SystemExit("Kan ikke laste lovdata eller søkemodellen. Kontroller data/ og den lokale modellbufferen.")
    with server:
        server.app = app
        print(f"Åpne http://{HOST}:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
