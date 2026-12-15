"""Ollama's local HTTP API; no cloud SDK or API key required.

API reference: https://docs.ollama.com/api/chat (Ollama: MIT license).
"""

import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


class ModelError(RuntimeError):
    pass


def _restore_json_latex(value):
    """Undo JSON control escapes produced when a model emits single-backslash LaTeX."""
    if isinstance(value, str):
        repaired = (value.replace("\b", r"\b").replace("\f", r"\f")
                    .replace("\t", r"\t").replace("\r", r"\r"))
        return repaired.replace(r"\tp(", "p(")
    if isinstance(value, list):
        return [_restore_json_latex(item) for item in value]
    if isinstance(value, dict):
        return {key: _restore_json_latex(item) for key, item in value.items()}
    return value


class Ollama:
    def __init__(self, model="qwen3:4b", url=None, timeout=180, num_ctx=16384):
        self.model = model
        self.url = (url or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")).rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx

    def complete(self, messages, schema, trace, step, images=None, num_ctx=None,
                 num_predict=3000, max_chars=48000):
        if sum(len(m["content"]) for m in messages) > max_chars:
            raise ModelError("Visible context exceeds the configured budget.")
        request_messages = [dict(message) for message in messages]
        image_records = []
        if images:
            encoded = []
            for image in images:
                path = Path(image)
                raw = path.read_bytes()
                encoded.append(base64.b64encode(raw).decode("ascii"))
                image_records.append({"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()})
            request_messages[-1]["images"] = encoded
        payload = {
            "model": self.model,
            "messages": request_messages,
            "stream": False,
            "think": False,
            "format": schema,
            "options": {"temperature": 0, "seed": 42, "num_ctx": num_ctx or self.num_ctx,
                        "num_predict": num_predict},
            "keep_alive": "30m",
        }
        traced_payload = dict(payload)
        traced_payload["messages"] = messages
        if image_records:
            traced_payload["images"] = image_records
        trace.emit("model_request", step=step, endpoint=self.url + "/api/chat", payload=traced_payload)
        started = time.monotonic()
        try:
            req = urllib.request.Request(
                self.url + "/api/chat", json.dumps(payload).encode(),
                {"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                result = json.load(response)
            trace.emit("model_response", step=step, latency_s=time.monotonic() - started, response=result)
            if result.get("done_reason") == "length":
                raise ModelError("Model response reached output limit; shorten the response.")
            return _restore_json_latex(json.loads(result["message"]["content"]))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            trace.emit("model_error", step=step, latency_s=time.monotonic() - started, error=str(exc))
            raise ModelError(str(exc)) from exc
