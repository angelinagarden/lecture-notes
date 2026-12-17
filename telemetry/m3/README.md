# Telemetry for lecture-notes

I reran your code at commit `73aebc0` unchanged: `lecture-notes eval` for `m2_loop`, `lean_loop`, `claim_check` and `one_call_baseline` on your 20 tasks, 3 times each (`--rep 0`, `1`, `2`), with `qwen3:4b` in Ollama and without `--judge`. Before the run, a separate script replaced some of your functions in memory (`Tools.call` for every action the model picks, `Ollama.complete` for model calls and token counts, plus the run itself) with versions that call your original code and also record what happened. Every model call, tool call and decision became one line in the files below, and all lines of one run share a `trace_id`.

## Files

- `traces_instructor_reruns.jsonl.gz`: 240 reruns (20 tasks × 4 variants × 3).
- `traces_blind_grading.jsonl.gz`: a blind second grading of the 80 notes from your own main run (`eval/m3_results`), no agent run here. A stronger model (`gpt-6-sol`) read each note twice without knowing the variant and answered whether it would mislead a student on a key formula, number or conclusion.

## Viewing the traces in Phoenix

The traces are meant to be viewed in Phoenix, an open-source UI for OpenTelemetry traces of LLM apps. Install it with `pip install arize-phoenix`, start it with `phoenix serve` and open http://localhost:6006 in the browser. Phoenix receives spans over OTLP at http://localhost:6006/v1/traces: read each file line by line, turn each line into an OTLP span with the same ids, times and attributes, and post them there, one Phoenix project per file. Every run then appears as one trace: the `run` span carries the task, variant and your `m3_success_proxy`, and under it you can step through each model call with its prompt and token counts and each action (read, search, save, finish) in the order they happened.

## Example: recording your own tool calls

Run this in the same Python process before your evaluation; every action the model picks is then written to `tool_calls.jsonl`.

```python
import json
from lecture_notes import agent

original_call = agent.Tools.call

def call_logged(self, action, arguments):
    result = original_call(self, action, arguments)
    with open("tool_calls.jsonl", "a") as f:
        f.write(json.dumps({
            "action": action,
            "arguments": str(arguments),
            "result": str(result)[:2000],
        }) + "\n")
    return result

agent.Tools.call = call_logged
# now start your evaluation (lecture-notes eval ...)
```
