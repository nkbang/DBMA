import pytest
from core.evaluation.sermon_quality_review import review, summarize
from core.evaluation.sermon_quality_rubric import WEIGHTS

def row(**kw):
    return dict(case_id="S01", model="test", mode="local", revision="abc",
                status="pending_review", generated_text="draft", **kw)

def assessment(**kw):
    return dict(scores=dict.fromkeys(WEIGHTS, 5), fatal_flags=[],
                reviewer="reviewer", notes="checked", **kw)

def test_errors_and_pending_count_in_denominator():
    a = row()
    b = dict(a, case_id="S02", status="error", generated_text="")
    c = dict(a, case_id="S03")
    result = summarize([a,b,c], [review(a, **assessment(adopted=True))])[0]
    assert result["attempted"] == 3
    assert result["counts"] == {"accepted":1,"error":1,"pending_review":1}
    assert result["accepted_per_attempt"] == pytest.approx(1/3)

def test_tampered_review_fails():
    a = row()
    r = review(a, **assessment())
    r["score"] = 99
    with pytest.raises(ValueError):
        summarize([a], [r])

def test_duplicate_review_fails():
    a = row()
    r = review(a, **assessment())
    with pytest.raises(ValueError):
        summarize([a], [r,r])

def test_error_not_reviewable():
    with pytest.raises(ValueError):
        review(dict(row(), status="error"), **assessment())

def test_missing_review_not_zero_quality():
    result = summarize([row()], [])[0]
    assert result["mean_reviewed_score"] is None
    assert result["accepted_per_attempt"] == 0

def test_invalid_editing_time():
    with pytest.raises(ValueError):
        review(row(), **assessment(editing_seconds=float("nan")))
