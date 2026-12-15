# Blackboard pilot evaluation

This pilot covers the first 20 minutes of Lecture 5, part 1. It tests technical
speech transcription, blackboard extraction, mathematical consistency, and
readable synthesis.

## Source

- Recording https://www.youtube.com/watch?v=igd8Ysme2DI
- Evaluated interval 00:00:00–00:20:00
- Transcript source YouTube original automatic captions

## Run

```bash
uv run lecture-notes eval-pilot \
  --notes runs/pilot-l5-board/notes.md \
  --output runs/pilot-l5-board/evaluation.json \
  --key-claims eval/pilot_l5_board/key_claims.json \
  --visual-claims eval/pilot_l5_board/visual_claims.json \
  --additional-claims eval/pilot_l5_board/additional_claims.json \
  --human-review eval/pilot_l5_board/human_review.json
```

The labels were drafted from the caption track and sampled frames during the
implementation pilot. They remain pending an independent human review. A
reviewer should watch the interval, verify every claim and timestamp, record
unsupported statements or important omissions in `human_review.json`, and then
replace the pending annotation status with their name and review date.
