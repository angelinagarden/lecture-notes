# Full-lecture pilot evaluation

This pilot evaluates **Lecture 1, including its seminar**, from the Fall 2026
Bayesian Methods in Machine Learning playlist. The note-producing workflow must
not receive the Russian reference conspect. It remains evaluation-only.

## Frozen sources

- Recording: https://www.youtube.com/watch?v=XwR767IfQHI
- Playlist: https://www.youtube.com/playlist?list=PLG6IZ-HVxvt8
- Russian course conspect: https://drive.google.com/file/d/1AQHXFYFA7V-Kt67lJGeEmzxdNkTk7KYJ/view
- Existing human-verified claims: `../key_claims.json`

The existing claims cover conditional distributions, independence, product and
chain rules, the burglary example, and the rare-disease example. They provide a
trusted initial subset rather than exhaustive full-lecture coverage.

## Run

```bash
ollama pull qwen3-vl:8b-instruct
uv sync --frozen --extra audio --extra cuda --extra dev
uv run lecture-notes create \
  'https://www.youtube.com/watch?v=XwR767IfQHI' \
  --output runs/pilot-l1/notes.md \
  --device cuda --model qwen3-vl:8b-instruct --research ask

uv run lecture-notes eval-pilot \
  --notes runs/pilot-l1/notes.md \
  --output runs/pilot-l1/evaluation.json
```

On the A100 pilot machine, `qwen3-vl:32b-instruct` is the quality-oriented model choice.
The 8B command above is the more portable default.

## Human work needed

1. Watch representative lecture intervals and add 15–30 visual-only claims to
   `visual_claims.json`. Each claim needs a timestamp, a description, acceptable
   English aliases, and phrases that would indicate a serious error.
2. Supply one or two realistic additional resources. Add the genuinely novel
   expected points to `additional_claims.json`, along with source locators.
3. Review the generated notes with `human_review.json`. Ground every factual
   correction in the recording, a visible frame, or the reference conspect.
4. Replace `pending` annotation statuses with reviewer names and the date before
   reporting semantic metrics.

The evaluator reports delivery, structure, citation counts, key-claim coverage,
visual-claim coverage, additional-source coverage, and a lexical duplication
indicator. The duplication indicator is diagnostic and needs human confirmation.
