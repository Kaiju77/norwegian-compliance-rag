"""Client for a local language model server (Ollama). Standard library only.

``OllamaChat.complete_json(system, user) -> dict`` is the only thing the rest
of the code needs; everything else takes such a callable, so tests pass a fake.
The only network call is to the model server whose address is passed in.
"""

import json
import urllib.request


class BadAnswer(ValueError):
    """The model's reply was not valid JSON (or not a JSON object)."""


class OllamaChat:
    def __init__(self, model="qwen3.5:9b", url="http://localhost:11434", num_ctx=8192, timeout=900):
        self.model = model
        self.url = url.rstrip("/")
        self.num_ctx = num_ctx
        self.timeout = timeout
        self.calls = 0
        self.prompt_tokens = 0
        self.output_tokens = 0
        self.seconds = 0.0  # model time reported by the server

    def build_body(self, system, user):
        return {
            "model": self.model, "stream": False, "format": "json", "think": False,
            "options": {"temperature": 0, "num_ctx": self.num_ctx},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }

    def complete_json(self, system, user):
        body = json.dumps(self.build_body(system, user)).encode("utf-8")
        req = urllib.request.Request(self.url + "/api/chat", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            res = json.loads(r.read())
        self.calls += 1
        self.prompt_tokens += res.get("prompt_eval_count", 0)
        self.output_tokens += res.get("eval_count", 0)
        self.seconds += (res.get("total_duration", 0)) / 1e9
        return parse_json_object(res.get("message", {}).get("content", ""))


def parse_json_object(text):
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as e:
        raise BadAnswer(f"not valid JSON: {text[:80]!r}") from e
    if not isinstance(data, dict):
        raise BadAnswer("JSON is not an object")
    return data


def ask_checked(complete_json, system, user, check, retries=1):
    """Ask; if the reply is broken or ``check(reply)`` returns an error string, ask again.

    Returns (reply, None) or (None, error message) after ``retries`` retries.
    """
    error = "no attempt"
    for _ in range(1 + retries):
        try:
            reply = complete_json(system, user)
        except (BadAnswer, OSError) as e:  # OSError covers network and timeout problems
            error = str(e)
            continue
        problem = check(reply) if isinstance(reply, dict) else "reply is not an object"
        if problem is None:
            return reply, None
        error = problem
    return None, error
