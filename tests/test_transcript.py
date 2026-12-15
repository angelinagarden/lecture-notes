import json
from types import SimpleNamespace

import pytest

from lecture_notes.transcript import _caption_rows, load_transcript, transcribe, youtube_captions


@pytest.mark.parametrize("rows", [[], [{"start": -1, "end": 2, "text": "bad"}],
    [{"start": 1, "end": 1, "text": "bad"}], [{"start": 0, "end": float("inf"), "text": "bad"}],
    [{"start": 4, "end": 6, "text": "a"}, {"start": 2, "end": 3, "text": "b"}]])
def test_rejects_invalid_segments(tmp_path, rows):
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps({"segments": rows}))
    with pytest.raises(ValueError):
        load_transcript(path)


def test_asr_failure_leaves_trace(tmp_path):
    output = tmp_path / "transcript.json"
    with pytest.raises(FileNotFoundError):
        transcribe(tmp_path / "missing.wav", output)
    events = [json.loads(line) for line in output.with_suffix(".asr.trace.jsonl").read_text().splitlines()]
    assert events[-1]["event"] == "asr_error"


def test_rejects_invalid_clip_without_loading_asr(tmp_path):
    with pytest.raises(ValueError, match="finite"):
        transcribe("missing.wav", tmp_path / "output.json", end=float("nan"))


def test_youtube_caption_rows_normalize_filter_and_keep_positive_duration():
    raw = {"events": [
        {"tStartMs": 0, "dDurationMs": 500, "segs": [{"utf8": "before"}]},
        {"tStartMs": 1000, "dDurationMs": 1000,
         "segs": [{"utf8": "Bayesian\n"}, {"utf8": " regression"}]},
        {"tStartMs": 2000, "dDurationMs": 0, "segs": [{"utf8": "prior"}]},
        {"tStartMs": 3000, "dDurationMs": 500, "segs": [{"utf8": "after"}]},
    ]}
    rows = _caption_rows(raw, start=1, end=3)
    assert [row["text"] for row in rows] == ["Bayesian regression", "prior"]
    assert rows[1]["end"] > rows[1]["start"]


def test_youtube_caption_rows_reject_invalid_interval():
    with pytest.raises(ValueError, match="finite"):
        _caption_rows({"events": []}, start=2, end=1)


def test_youtube_captions_prefers_original_without_requesting_translations(tmp_path, monkeypatch):
    monkeypatch.setattr("lecture_notes.transcript.shutil.which", lambda name: "/bin/yt-dlp")
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        template = command[command.index("-o") + 1]
        path = template.replace("%(ext)s", "en-orig.json3")
        payload = {"events": [
            {"tStartMs": 1000, "dDurationMs": 1000,
             "segs": [{"utf8": "maximum evidence"}]}
        ]}
        with open(path, "w", encoding="utf-8") as stream:
            json.dump(payload, stream)
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr("lecture_notes.transcript.subprocess.run", fake_run)
    output = tmp_path / "transcript.json"
    data = youtube_captions("https://www.youtube.com/watch?v=test", output)
    assert len(calls) == 1
    assert calls[0][calls[0].index("--sub-langs") + 1] == ".*-orig"
    assert data["asr"]["language"] == "en-orig"
    assert load_transcript(output)["segments"][0]["text"] == "maximum evidence"
