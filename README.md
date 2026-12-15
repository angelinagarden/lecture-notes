# Lecture notes

**Group:** Dzhamilia Erkenova, Iuliia Liutova

## M4 peer review of AI Research Digest Agent

[Presentation (PDF)](m4/peer-review-presentation.pdf) | [PowerPoint](m4/peer-review-presentation.pptx) | [10-minute script](m4/presentation-script.md) | [Full review](REVIEW.md)

# Task definition

### What does the agent do?

The agent transcribes video and audio recordings into notes with optional additional context.

# End-to-end multimodal workflow

The current `create` command accepts one lecture recording plus any number of
additional resources. It transcribes audio, samples changing slides and
whiteboards, analyzes the frames with a local vision-language model, creates
conceptual study notes, and performs a final source review. Supported
resources are PDF, DOCX, PPTX, Markdown, text, and webpages.

Model inference is local by default, with an explicit API option described
below. Web access occurs for a user-supplied URL, a YouTube video or caption
download, approved research, or an explicitly selected API provider.

Requirements are Python 3.11+, `uv`, FFmpeg, and Ollama 0.12.7 or newer. Install
the project and pull a local vision model:

```bash
uv sync --frozen --extra audio --extra cuda --extra dev
ollama pull qwen3-vl:8b-instruct
ollama serve
```

In a second terminal, run Lecture 1 with interactive research approval:

```bash
uv run lecture-notes create \
  'https://www.youtube.com/watch?v=XwR767IfQHI' \
  --output runs/pilot-l1/notes.md \
  --device cuda --model qwen3-vl:8b-instruct --research ask
```

The command prints progress after transcription, frame selection, every visual
batch, every lecture section, assembly, and the final audit. The default
`--quality balanced` profile samples every 45 seconds and retains a frame at
least every three minutes. Use `--quality fast` for 90-second sampling or
`--quality thorough` for the dense 20-second sampling used by the pilot. An
explicit `--frame-interval` overrides the selected profile.

For a YouTube URL, `create` first retrieves the original subtitle or automatic
caption track. This was substantially more accurate than local Whisper on the
Russian and English technical speech in the blackboard pilot. If YouTube has no
usable track, the default `--captions auto` falls back to local Whisper. Use
`--captions yes` to require YouTube captions or `--captions no` to force local
transcription. A local media file always uses Whisper. Supplying `--transcript`
uses that transcript directly.

Add resources as more positional inputs:

```bash
uv run lecture-notes create lecture.mp4 slides.pptx reading.pdf article.docx \
  'https://example.org/reference' \
  --output runs/lecture/notes.md --research ask
```

When only reading material is supplied, the interactive CLI asks whether the
input set is complete and then creates notes from it. Automated runs use
`--non-interactive` together with `--research yes` or `--research no`.
With `--research ask`, the agent always reports whether it recommends a small
web search, shows possible queries, and asks whether it may find additional
useful facts. `--research yes` and `--research no` make that decision without a
prompt.

Timestamped transcript segments and video frames are retained as internal
evidence. The student-facing Markdown omits timestamps and routine screenshots.
Simple causal graphs are recreated in Markdown. Supplementary material appears
under `Additional Information` with `[S#, locator]` citations, and seminar
material receives its own section.

One `create` invocation produces one Markdown file for one recording. Long
recordings are processed in time windows and then merged into a single thematic
guide, so those windows do not appear as repeated lecture headings. Run the
command once per playlist lecture and choose a separate `--output` for each file.

Each run also creates `notes.artifacts/` with the transcript, retained frames,
visual observations, extracted evidence and intermediate section notes, plus a
workflow trace and statistics file. If a model call or processing stage fails,
the command preserves the best completed sections or produces extractive notes.
`status=fallback` makes degraded delivery visible while `notes_returned` records
whether the user still received a notes file.

Final composition is hierarchical so a long lecture cannot exhaust one model
response. If final composition is interrupted or fails, reuse the saved evidence
without repeating ASR or visual analysis:

```bash
uv run lecture-notes create lecture.mp4 \
  --output runs/lecture/notes.md --resume \
  --research no --non-interactive --model qwen3-vl:8b-instruct
```

The quality-oriented pilot on an A100 80 GB used `qwen3-vl:32b-instruct`, a
65,536 token context window, and `--quality thorough`. Its clean first pass over
the 3-hour-20-minute recording took about 49 minutes. That measurement includes
159 visual observations and eleven section drafts. It does not include later
development reruns. The 8B model with balanced sampling is the portable default.

### Optional API provider

Ollama remains the default. A hosted model that supports the OpenAI Responses
API, structured outputs, and image input can be selected explicitly. The API key
is read from an environment variable and is never written to workflow traces.

```bash
export OPENAI_API_KEY='...'
uv run lecture-notes create lecture.mp4 \
  --output runs/lecture/notes.md \
  --provider openai --model YOUR_VISION_MODEL \
  --research no --non-interactive
```

Use `--api-base` for a compatible endpoint and `--api-key-env` to select a
different key variable. See the official [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart)
and [Responses API reference](https://developers.openai.com/api/reference/resources/responses/methods/create).

## Full-lecture pilot evaluation

The Russian conspect is kept hidden from the note-producing workflow. Evaluate
the generated Lecture 1 notes against the existing human-verified claims and the
new visual/additional-source annotation files:

```bash
uv run lecture-notes eval-pilot \
  --notes runs/pilot-l1/notes.md \
  --output runs/pilot-l1/evaluation.json
```

See [`eval/pilot_l1/README.md`](eval/pilot_l1/README.md) for the human annotation
tasks, metrics and evaluation limitations.

The first 20 minutes of the blackboard-heavy Lecture 5 pilot have a separate
formula and visual claim set in
[`eval/pilot_l5_board/README.md`](eval/pilot_l5_board/README.md). Its labels are
still pending independent human verification.

# M2/M3 legacy agent and frozen evaluations

This implementation follows the proposal above with a deliberately smaller scope.
**All model inference is local.** The model chooses its next tool and arguments,
can return to transcript passages, saves/revises notes, and chooses `finish`.
Code bounds execution and validates tools; it does not prescribe their order.

## Video showcase

https://drive.google.com/file/d/1_r11P9_SnXLTjgA6NUg0V-pKBpXZL1Gr/view?usp=sharing



## Quick start (frozen lecture tasks, no audio setup required)

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/),
and [Ollama](https://ollama.com/download). Internet is needed for initial downloads,
not subsequent inference. Allow about 8 GB free disk for the basic runtime/model;
audio/CUDA dependencies need more. CPU inference is supported but slower.

```bash
uv sync --frozen --extra dev
ollama serve
```

Leave the server running; in a **second terminal**, from this repository:

(If Ollama is already running, skip `ollama serve`.)

```bash
ollama pull qwen3:4b
uv run lecture-notes --help
uv run lecture-notes run \
  --transcript eval/lecture_excerpt.json \
  --start 184.35 --end 331.6 \
  --task "Make study notes on conditional probability and independence." \
  --output runs/demo/notes.md
```

M3 variants use the same entry point:

```bash
uv run lecture-notes run --variant lean_loop \
  --transcript eval/lecture_excerpt.json --start 184.35 --end 331.6 \
  --task "Make study notes on conditional probability and independence." \
  --output runs/lean-demo/notes.md
uv run lecture-notes run --variant claim_check \
  --transcript eval/lecture_excerpt.json --start 184.35 --end 331.6 \
  --task "Make study notes on conditional probability and independence." \
  --output runs/check-demo/notes.md
```

The frozen data is committed, so this command needs no lecture download or ASR.
Each run creates:

- `notes.md`: timestamped Markdown notes (a draft if the run fails to finish).
- `notes.trace.jsonl`: flushed structured events: exact model requests/responses,
  short decision summaries, tool arguments/results, final answer, and run status.
- `notes.stats.json`: finish status, steps/calls, latency, API spend.

Exit status `0` means the model chose to finish; `2` means the loop did not finish.
**Finishing is not a factual-correctness guarantee.** Existing outputs/traces are
never silently overwritten: use a new output path for each run.

## Your own audio/video

Install FFmpeg using your OS package manager (e.g. `sudo apt-get install ffmpeg`
on Ubuntu), then install the audio extra:

```bash
uv sync --frozen --extra audio --extra dev
uv run lecture-notes run \
  --media /path/to/lecture.mp4 --start 0 --end 180 \
  --task "Make concise study notes, preserving definitions and important examples." \
  --output runs/my-lecture/notes.md
```

This first runs local English ASR (`small.en`, CPU int8 by default), then the
model-directed notes loop. It also saves the timestamped transcript and ASR trace.
This legacy `run` entry point uses the video's **audio track only**. Use `create`
for slide and whiteboard analysis.
Use `--asr-model small` for multilingual Whisper; multilingual quality is not evaluated.
Prefer 2–10 minute sections for this MVP; whole-lecture coverage is not guaranteed.

For reusable ASR, independently of notes:

```bash
uv run lecture-notes transcribe /path/to/lecture.mp4 \
  --start 0 --end 180 --output runs/transcript.json
uv run lecture-notes run --transcript runs/transcript.json \
  --task "Make study notes." --output runs/notes.md
```

Optional terminology/context: `--context glossary.md` (UTF-8 text, maximum 12,000
characters). Context is explicitly marked as non-lecture evidence. PDF ingestion
is not implemented; the supplied conspect is used only as evaluation reference.

### GPU ASR

Add `--device cuda` when CUDA 12 and cuDNN 9 are installed. The tested machine
already has these libraries. On a clean CUDA-capable machine, one option is:

```bash
uv pip install nvidia-cublas-cu12==12.8.4.1 nvidia-cudnn-cu12==9.10.2.21
export LD_LIBRARY_PATH="$(uv run python -c 'import importlib.util; print(":".join(str(next(iter(importlib.util.find_spec(m).submodule_search_locations)))+"/lib" for m in ("nvidia.cublas", "nvidia.cudnn")))')${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
uv run lecture-notes transcribe /path/to/lecture.mp4 \
  --device cuda --output runs/gpu-transcript.json
```

If library discovery fails, use the CPU default; frozen-sample evaluation does not
need ASR or CUDA. ASR uses batched inference (GPU batch 16, CPU batch 4).

## Evaluation and tests

```bash
uv run pytest -q
uv run lecture-notes eval --output runs/eval-smoke --limit 2
uv run lecture-notes eval --output runs/eval-full --judge
```

By default, M3 evaluation runs `m2_loop`, `lean_loop`, `claim_check`, and the
`one_call_baseline`. Restrict a smoke run with, for example,
`--variants lean_loop claim_check --limit 2`. Use `--timeout 600` on slower CPU
machines. Key-claim labels are loaded from `eval/key_claims.json` and must be marked
team-verified there before measured results are reported.

The same frozen tasks and source intervals are given to the agent and one-call
baseline. Expected concepts are **not** passed to either. `--judge` adds a separate,
fallible local grounding/clarity assessment. It does not influence notes.
Evaluation emits per-task notes/traces/statistics, `results.json`, and `summary.json`.
Use a new output directory each time. See [the M2 report](docs/M2_REPORT.md) for
results, sample provenance, limitations, and three annotated failure traces.

**First measured results (20 section tasks):** agent finished 19/20; the
structure-and-coverage success proxy passed 19/20 versus baseline 15/20.
Lexical coverage was 97.5% versus 100%; mean generation latency 8.40 s versus
5.16 s. The loop helps formatting, but a factual-quality improvement is **not
established**. These are one-recording results, not general accuracy estimates.

If a long evaluation is interrupted, resume without losing completed tasks:

```bash
uv run lecture-notes eval --output runs/eval-full --judge --resume
```

Use the same sample/model/options. Incomplete attempts are archived under
`interrupted/`, not overwritten or counted as successful tasks.

See the [M3 report](docs/M3_REPORT.md) for the pre-registered mechanisms, four-way
measured comparison, per-task costs, pass³ analysis, and rational winner selection. Committed M3 artifacts
live under `eval/m3_results/`, `eval/m3_passk_run{2,3}/`, and
`eval/m3_others_passk_run{2,3}/`.
The [M3 recording script](docs/M3_RECORDING_SCRIPT.md) gives a timed 3–5 minute
voiceover and exact commands for showing two variants on the same task live.

## How this relates to M1

| M1 proposal | M2 implementation / reason |
|---|---|
| Qwen3-Omni-30B, Qwen3-ASR, VideoLLaMA | Qwen3 4B Q4_K_M via Ollama and Whisper small.en: faster setup and measurement within the time budget. Exact tested metadata is in `eval/results/runtime.json`; Ollama tags can change. |
| Act → reason → write → observe/revise | Model-selected `read_transcript`, `search_transcript`, `save_notes`, `finish`; draft feedback can trigger another read or revision. |
| Short-term memory and scratchpad | Visible conversation history, tool observations, current Markdown draft. No hidden chain-of-thought is requested or logged. |
| Long-term course knowledge base | Deferred; saved transcript/notes artifacts are not an automatic retrieval system. |
| Audio/video synchronization | Timestamped audio segments/citations only. Visual-only information remains a known limitation. |
| Speaker mapping, PDFs, web research | Deferred rather than superficially implemented. No diarization or web tools. |

Safety/recovery: tools have fixed capabilities, bounded observations, interval and
argument validation, recoverable tool errors/empty search results, a bounded model
retry, HTTP timeouts, and a maximum of 10 decisions by default (`--max-steps`).
The model cannot execute shell commands or choose arbitrary output paths.
Local API defaults to `http://127.0.0.1:11434`; override with `OLLAMA_HOST`.
Do not expose Ollama publicly; transcripts can contain private information.
