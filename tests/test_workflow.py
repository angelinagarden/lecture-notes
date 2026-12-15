import json

import pytest

from lecture_notes.model import ModelError
from lecture_notes.workflow import (
    _clean_study_markdown,
    _section_is_incomplete,
    run_workflow,
    validate_workflow_notes,
)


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
        {"issues": [], "markdown": final},
    ])
    output = tmp_path / "notes.md"
    progress = []
    stats = run_workflow([source], output, model, research_policy="no",
                         progress=progress.append)
    assert stats["status"] == "finished"
    assert stats["notes_returned"]
    assert stats["validation_issues"] == []
    assert "[S1, document]" in output.read_text()
    assert "Additional Information" not in output.read_text()
    evidence = json.loads((tmp_path / "notes.artifacts" / "evidence.json").read_text())
    assert evidence["resources"][0]["id"] == "S1"
    assert progress[0].startswith("Classifying")
    assert progress[-1].startswith("Saved notes")


def test_research_ask_always_requests_user_decision(tmp_path):
    source = tmp_path / "reading.md"
    source.write_text("A supplied source is sufficient for the requested notes.")
    final = ("# Reading Notes\n\n## Main Point\n\nThe supplied source is sufficient."
             "\n\n## Sources\n\n- [S1] reading.md")
    model = WorkflowModel([
        {"markdown": "The supplied source is sufficient [S1, document].",
         "main_points": ["Source sufficiency"]},
        {"needed": False, "reason": "The source already covers the task.",
         "queries": ["optional background for source topic"]},
        {"issues": [], "markdown": final},
    ])
    decisions = []
    stats = run_workflow(
        [source], tmp_path / "notes.md", model, research_policy="ask",
        ask_research=lambda plan: decisions.append(plan) or False,
    )
    assert stats["status"] == "finished"
    assert len(decisions) == 1
    assert decisions[0]["needed"] is False
    assert decisions[0]["queries"] == ["optional background for source topic"]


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


def test_workflow_note_validation_rejects_latex_inside_mermaid():
    notes = ("# Notes\n\n" + "Detailed content. " * 20
             + "\n\n```mermaid\nflowchart TD\nA[Input \\mathbf{x}] --> B[Target]\n```\n")
    assert "Mermaid labels contain LaTeX syntax that may not render." in (
        validate_workflow_notes(notes, True, False)
    )


def test_clean_study_markdown_removes_navigation_and_repairs_latex():
    draft = ("### Lecture 1: Rule (00:00:00–00:20:00)\n\n"
             "[Lecture 00:01:00] $p(x)=\\text{∫} p(x,y)dy$\n\n"
             "![Board](frames/frame.jpg)\n")
    cleaned = _clean_study_markdown(draft)
    assert "Lecture 1" not in cleaned
    assert "00:01:00" not in cleaned
    assert "![" not in cleaned
    assert r"\int" in cleaned


def test_validation_detects_inconsistent_gaussian_matrix_convention():
    draft = (r"# Notes" + "\n\n" + "Explanation. " * 30
             + r"The precision matrix $ \mathbf{C} $ is positive definite. "
             + r"The integral is $(2\pi)^{d/2} \sqrt{\det(\mathbf{C})}$.")
    assert any("both a precision and a covariance" in issue
               for issue in validate_workflow_notes(draft, True, False))


def test_section_incomplete_detects_truncated_sentence():
    assert _section_is_incomplete({"markdown": "A complete paragraph.\n\nThe Bayesian column under"})
    assert not _section_is_incomplete({"markdown": "A complete paragraph.\n\nFinal conclusion."})


def test_resume_reuses_saved_evidence_and_replaces_fallback(tmp_path):
    output = tmp_path / "notes.md"
    output.write_text("# Fallback Notes\n\nSaved evidence remains available.\n")
    artifacts = tmp_path / "notes.artifacts"
    artifacts.mkdir()
    evidence = {
        "media": {"source": None, "path": None},
        "visuals": [],
        "sections": [],
        "resources": [{"id": "S1", "title": "Reading", "source": "reading.md"}],
        "resource_summaries": [{
            "id": "S1", "title": "Reading", "source": "reading.md",
            "parts": [{"markdown": "- A grounded concept [S1, document].",
                       "main_points": ["A grounded concept"]}],
        }],
        "research_summaries": [],
    }
    (artifacts / "evidence.json").write_text(json.dumps(evidence))
    composed = "# Reading Notes\n\n## Concept\n\n- A grounded concept [S1, document].\n\n## Sources\n\n- [S1] Reading — reading.md"
    model = WorkflowModel([
        {"issues": [], "markdown": composed},
    ])
    stats = run_workflow([tmp_path / "ignored.md"], output, model,
                         research_policy="no", resume=True)
    assert stats["status"] == "finished"
    assert stats["resumed_from"].endswith("evidence.json")
    assert output.read_text().startswith("# Reading Notes")
    assert (tmp_path / "notes.resume.trace.jsonl").exists()
