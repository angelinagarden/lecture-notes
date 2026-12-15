import json

import pytest

from lecture_notes.model import ModelError
from lecture_notes.workflow import run_workflow, validate_workflow_notes


class WorkflowModel:
    model = "workflow-test-model"

    def __init__(self, responses):
        self.responses = iter(responses)

    def complete(self, messages, schema, trace, step, **options):
        trace.emit("model_request", step=step, messages=messages, options=options)
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        trace.emit("model_response", step=step, response=response)
        return response


def test_document_only_workflow_returns_cited_notes(tmp_path):
    source = tmp_path / "reading.md"
    source.write_text("A posterior predictive check compares replicated observations with data.")
    final = "# Reading Notes\n\n## Posterior Predictive Checks\n\n- Posterior predictive checks compare replicated observations with observed data and can reveal systematic discrepancies between a fitted model and the data-generating process [S1, document].\n\n## Sources\n\n- [S1] reading.md"
    model = WorkflowModel([
        {"markdown": "- Posterior predictive checking is useful [S1, document].",
         "main_points": ["Posterior predictive checking"]},
        {"needed": False, "reason": "The source is sufficient.", "queries": []},
        {"markdown": final},
        {"issues": [], "markdown": final},
    ])
    output = tmp_path / "notes.md"
    stats = run_workflow([source], output, model, research_policy="no")
    assert stats["status"] == "finished"
    assert stats["notes_returned"]
    assert stats["validation_issues"] == []
    assert "[S1, document]" in output.read_text()
    assert "Additional Information" not in output.read_text()
    evidence = json.loads((tmp_path / "notes.artifacts" / "evidence.json").read_text())
    assert evidence["resources"][0]["id"] == "S1"


def test_workflow_returns_fallback_when_model_is_offline(tmp_path):
    source = tmp_path / "reading.txt"
    source.write_text("A source fact that should remain available in fallback notes.")
    output = tmp_path / "notes.md"
    model = WorkflowModel([ModelError("offline"), ModelError("offline"), ModelError("offline")])
    stats = run_workflow([source], output, model, research_policy="no")
    assert stats["status"] == "fallback"
    assert stats["notes_returned"]
    assert "source fact" in output.read_text().casefold()


def test_workflow_preserves_notes_when_interrupted(tmp_path):
    source = tmp_path / "reading.txt"
    source.write_text("Evidence that must survive an interrupted model call.")
    output = tmp_path / "notes.md"
    with pytest.raises(KeyboardInterrupt):
        run_workflow([source], output, WorkflowModel([KeyboardInterrupt()]), research_policy="no")
    assert output.exists()
    assert "must survive" in output.read_text().casefold()


def test_workflow_note_validation_requires_source_separation():
    notes = "# Notes\n" + "Detailed lecture content. " * 12 + "[Lecture 00:00:10]"
    assert validate_workflow_notes(notes, True, False) == []
    assert validate_workflow_notes(notes, True, True)
