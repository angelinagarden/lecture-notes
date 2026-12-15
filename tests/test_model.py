import io
import json
import urllib.request

from lecture_notes.model import OpenAIResponses, _restore_json_latex


def test_restore_json_latex_control_escapes_recursively():
    value = {"markdown": "\x08oxed \x0crac \theta \rho", "items": ["\text", "\tp(x)"]}
    restored = _restore_json_latex(value)
    assert restored["markdown"] == r"\boxed \frac \theta \rho"
    assert restored["items"] == [r"\text", "p(x)"]


def test_openai_responses_uses_schema_and_image_without_tracing_key(monkeypatch, tmp_path):
    captured = {}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        body = {"status": "completed", "output": [{"content": [
            {"type": "output_text", "text": '{"answer":"grounded"}'}
        ]}]}
        return Response(json.dumps(body).encode())

    class Trace:
        def __init__(self):
            self.events = []

        def emit(self, event, **fields):
            self.events.append((event, fields))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    image = tmp_path / "board.jpg"
    image.write_bytes(b"image bytes")
    trace = Trace()
    model = OpenAIResponses("vision-model", "secret", timeout=25)
    schema = {"type": "object", "properties": {"answer": {"type": "string"}},
              "required": ["answer"], "additionalProperties": False}
    result = model.complete([{"role": "user", "content": "Read the board."}], schema,
                            trace, 1, images=[image])

    payload = json.loads(captured["request"].data)
    assert result == {"answer": "grounded"}
    assert captured["timeout"] == 25
    assert payload["text"]["format"]["schema"] == schema
    assert payload["input"][0]["content"][1]["type"] == "input_image"
    assert captured["request"].get_header("Authorization") == "Bearer secret"
    assert "secret" not in json.dumps(trace.events)
