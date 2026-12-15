import pytest
from core.evaluation.sermon_regression import compare
from core.evaluation.sermon_quality_review import review
from core.evaluation.sermon_quality_rubric import WEIGHTS

def fixture():
    old = dict(case_id="S01", case_sha256="fixed", model="local", mode="rag",
               revision="old", status="pending_review", generated_text="draft")
    new = dict(old, revision="new", generated_text="revision")
    return old, new, {"S01":"fixed"}

def score(row, overrides=None, flags=None):
    scores = dict.fromkeys(WEIGHTS, 5)
    scores.update(overrides or {})
    return review(row, scores=scores, fatal_flags=flags or [],
                  reviewer="pastor", notes="synthetic test")

def test_pass_requires_manual_release():
    a,b,h = fixture()
    r = compare([a],[b],[score(a)],[score(b)],h)
    assert r["status"] == "eligible_for_manual_review"
    assert r["automatic_release"] is False
    assert r["mean_delta"] == 0

def test_missing_review_blocks():
    a,b,h = fixture()
    assert compare([a],[b],[score(a)],[],h)["status"] == "blocked"

def test_changed_case_rejected():
    a,b,h = fixture()
    b["case_sha256"] = "changed"
    with pytest.raises(ValueError):
        compare([a],[b],[score(a)],[score(b)],h)

def test_fatal_blocks_even_perfect_score():
    a,b,h = fixture()
    r = compare([a],[b],[score(a)],[score(b,flags=["doctrinal_error"])],h)
    assert r["status"] == "blocked"

def test_exegesis_regression_blocks():
    a,b,h = fixture()
    r = compare([a],[b],[score(a)],[score(b,{"exegesis":4})],h)
    assert r["status"] == "blocked"
    assert any("exegesis regression" in s for s in r["blockers"])

def test_invalid_citation_blocks():
    a,b,h = fixture()
    b["citation_diagnostics"] = {"invalid_labels":[16]}
    assert compare([a],[b],[score(a)],[score(b)],h)["status"] == "blocked"

def test_missing_holdout_case_rejected():
    a,b,h = fixture()
    h["S02"] = "second"
    with pytest.raises(ValueError):
        compare([a],[b],[score(a)],[score(b)],h)
