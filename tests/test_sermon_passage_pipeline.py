import pytest
from core.evaluation.sermon_passage_pipeline import run_pipeline
from core.evaluation.sermon_citation_audit import citation_report, revision_report

CASE = {"reference":"test", "scripture":"synthetic passage", "context":"synthetic context"}

def test_pipeline_order_and_review_gate():
    prompts = []
    def generate(prompt):
        prompts.append(prompt)
        return f"stage-{len(prompts)}"
    trace = {}
    result = run_pipeline(CASE, "[자료1] synthetic evidence", generate, trace=trace)
    assert list(trace) == ["analysis", "draft", "critique", "revision", "audit"]
    assert result["generated_text"] == "stage-4"
    assert result["status"] == "pending_review"
    assert "stage-3" in prompts[3]
    assert "stage-4" in prompts[4]
    assert all("synthetic evidence" in p for p in prompts)

def test_empty_evidence_stops_before_call():
    with pytest.raises(ValueError):
        run_pipeline(CASE, "", lambda p: pytest.fail("unexpected call"))

def test_partial_trace_survives_failure():
    trace = {}
    outputs = iter(["analysis", "draft", ""])
    with pytest.raises(ValueError, match="Empty critique"):
        run_pipeline(CASE, "evidence", lambda p: next(outputs), trace=trace)
    assert list(trace) == ["analysis", "draft"]

def test_citation_range():
    result = citation_report("[자료1] [자료 15] [자료16] [자료0]", 15)
    assert result["invalid_labels"] == [0, 16]
    assert result["status"] == "invalid"
    assert result["semantic_support_verified"] is False

def test_no_citation_not_verified():
    assert citation_report("no references", 15)["status"] == "unchecked"

def test_revision_not_quality_proof():
    result = revision_report("[자료2]", "[자료1]", 2)
    assert result["removed_labels"] == [2]
    assert result["added_labels"] == [1]
    assert result["quality_improvement_verified"] is False
