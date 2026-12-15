import json
import pytest

from core.evaluation.sermon_semantic_review import inspect_sermon
from core.evaluation.sermon_source_overlap import compare_sources
from core.evaluation.sermon_guided_revision import revise_once

CASE = {"reference": "synthetic reference", "scripture": "synthetic passage", "context": "synthetic context"}
ORIGINAL = "A synthetic sermon with an unnecessary repetition."
CANDIDATE = "A revised synthetic sermon."
FINDING = {"area": "semantic_repetition", "excerpt": "unnecessary repetition", "reason": "Review this wording."}

def response(findings):
    return json.dumps({"central_message": "synthetic central message", "findings": findings})

def test_semantic_report_requires_human_verification():
    result = inspect_sermon(CASE, "evidence", ORIGINAL, lambda _: response([FINDING]))
    assert result["findings"] == [FINDING]
    assert result["semantic_verified"] is False
    assert result["originality_verified"] is False

def test_semantic_report_rejects_invented_excerpt():
    with pytest.raises(ValueError, match="not present"):
        inspect_sermon(CASE, "", ORIGINAL, lambda _: response([dict(FINDING, excerpt="not in the sermon")]))

def test_semantic_report_rejects_unknown_area():
    with pytest.raises(ValueError, match="Invalid finding area"):
        inspect_sermon(CASE, "", ORIGINAL, lambda _: response([dict(FINDING, area="unknown")]))

def test_overlap_records_source_and_match_length():
    result = compare_sources("one two three four", [{"id":"source","text":"zero one two three end"}], window=3)
    assert result["matches"] == [{"source_id":"source","matched_sermon_tokens":3}]
    assert result["originality_verified"] is False

def test_overlap_without_sources_is_unchecked():
    assert compare_sources(ORIGINAL, [])["status"] == "not_checked"

def test_duplicate_comparison_source_rejected():
    source = {"id":"source","text":"synthetic text"}
    with pytest.raises(ValueError, match="duplicate"):
        compare_sources(ORIGINAL, [source,source])

def test_guided_revision_preserves_both_outputs():
    outputs = iter([response([FINDING]), response([])])
    result = revise_once(CASE, "evidence", ORIGINAL, lambda _: CANDIDATE, lambda _: next(outputs))
    assert result["original"] == ORIGINAL
    assert result["candidate"] == CANDIDATE
    assert result["status"] == "pending_human_review"
    assert result["quality_improvement_verified"] is False

def test_no_findings_does_not_trigger_generation_or_approval():
    result = revise_once(CASE, "", ORIGINAL, lambda _: pytest.fail("unexpected generation"), lambda _: response([]))
    assert result["candidate"] is None
    assert result["status"] == "no_findings_reported"
    assert result["quality_improvement_verified"] is False

def test_empty_guided_revision_rejected():
    with pytest.raises(ValueError, match="Empty revision"):
        revise_once(CASE, "", ORIGINAL, lambda _: "", lambda _: response([FINDING]))
