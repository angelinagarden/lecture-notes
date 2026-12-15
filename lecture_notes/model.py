"""Local Ollama and optional OpenAI Responses API model clients.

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


class OpenAIResponses:
    """Minimal Responses API client with structured output and image input."""

    def __init__(self, model, api_key, url="https://api.openai.com/v1", timeout=180,
                 num_ctx=16384):
        if not api_key:
            raise ValueError("An API key is required for the OpenAI provider.")
        self.model = model
        self.api_key = api_key
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx

    def complete(self, messages, schema, trace, step, images=None, num_ctx=None,
                 num_predict=3000, max_chars=48000):
        del num_ctx  # The hosted API manages its model context window.
        if sum(len(message["content"]) for message in messages) > max_chars:
            raise ModelError("Visible context exceeds the configured budget.")
        input_items = []
        for message in messages:
            input_items.append({"role": message["role"], "content": [
                {"type": "input_text", "text": message["content"]}
            ]})
        image_records = []
        for image in images or []:
            path = Path(image)
            raw = path.read_bytes()
            suffix = path.suffix.casefold().lstrip(".") or "jpeg"
            mime = "image/jpeg" if suffix in {"jpg", "jpeg"} else f"image/{suffix}"
            input_items[-1]["content"].append({
                "type": "input_image",
                "image_url": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}",
            })
            image_records.append({"path": str(path),
                                  "sha256": hashlib.sha256(raw).hexdigest()})
        payload = {
            "model": self.model,
            "input": input_items,
            "text": {"format": {"type": "json_schema", "name": "lecture_notes_result",
                                  "strict": True, "schema": schema}},
            "max_output_tokens": num_predict,
        }
        traced_payload = {**payload, "input": messages}
        if image_records:
            traced_payload["images"] = image_records
        endpoint = self.url + "/responses"
        trace.emit("model_request", step=step, endpoint=endpoint, payload=traced_payload)
        started = time.monotonic()
        try:
            request = urllib.request.Request(
                endpoint, json.dumps(payload).encode(),
                {"Content-Type": "application/json",
                 "Authorization": f"Bearer {self.api_key}"},
            )
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.load(response)
            trace.emit("model_response", step=step, latency_s=time.monotonic() - started,
                       response=result)
            if result.get("status") == "incomplete":
                reason = result.get("incomplete_details", {}).get("reason", "unknown")
                raise ModelError(f"Model response was incomplete: {reason}.")
            output_text = result.get("output_text", "")
            if not output_text:
                output_text = "".join(
                    content.get("text", "")
                    for item in result.get("output", [])
                    for content in item.get("content", [])
                    if content.get("type") == "output_text"
                )
            return _restore_json_latex(json.loads(output_text))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            trace.emit("model_error", step=step, latency_s=time.monotonic() - started,
                       error=str(exc))
            raise ModelError(str(exc)) from exc
