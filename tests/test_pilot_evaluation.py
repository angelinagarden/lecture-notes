import json

from lecture_notes.pilot_evaluation import evaluate_pilot


def test_pilot_evaluation_scores_delivery_claims_and_duplicates(tmp_path):
    notes = tmp_path / "notes.md"
    notes.write_text("# Notes\n\n## Lecture\n\n- The prior is updated to a posterior [Lecture 00:00:10].\n\n"
                     "## Seminar Study Guide\n\n- A worked problem. [Lecture 00:01:00]\n\n"
                     "## Additional Information\n\n- The prior is updated to a posterior [S1, p. 2].\n\n"
                     "## Sources\n\n- [S1] source", encoding="utf-8")
    claims = tmp_path / "claims.json"
    claims.write_text(json.dumps({"annotation_status": "verified", "claims": [{
        "id": "posterior", "description": "prior to posterior",
        "required": [["prior"], ["posterior"]], "forbidden": []}]}))
    output = tmp_path / "evaluation.json"
    result = evaluate_pilot(notes, output, claims)
    assert result["delivery"]["returned"]
    assert result["key_claims"]["key_claim_score"] == 1
    assert result["structure"]["seminar_section"]
    assert result["citations"]["lecture"] == 2
    assert result["additional_duplicate_ratio"] == 1
    assert output.exists()
