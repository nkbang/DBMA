import pytest
from core.evaluation.sermon_quality_rubric import WEIGHTS, assess

def test_perfect_requires_review():
    scores = dict.fromkeys(WEIGHTS, 5)
    assert assess(scores, [])["status"] == "pending_review"
    assert assess(scores, [], human_verified=True)["status"] == "accepted"

def test_fatal_overrides_score():
    assert assess(dict.fromkeys(WEIGHTS, 5), ["fabricated_source"],
                  human_verified=True)["status"] == "rejected"

def test_invalid_scores():
    with pytest.raises(ValueError):
        assess({}, [])
    with pytest.raises(ValueError):
        assess(dict.fromkeys(WEIGHTS, True), [])

def test_threshold():
    assert assess(dict.fromkeys(WEIGHTS, 4), [], human_verified=True)["score"] == 80
    assert assess(dict.fromkeys(WEIGHTS, 4), [], human_verified=True)["status"] == "revise"
