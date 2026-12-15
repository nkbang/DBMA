import pytest
from core.evaluation.sermon_training_export import export_examples, text_hash
from core.evaluation.sermon_quality_review import review, identity
from core.evaluation.sermon_quality_rubric import WEIGHTS

def fixtures():
    row = dict(case_id="S1", case_sha256="case1", model="test", mode="local",
               revision="abc", status="pending_review", generated_text="draft")
    r = review(row, scores=dict.fromkeys(WEIGHTS, 3), fatal_flags=[],
               reviewer="pastor", notes="Improve exegesis", revised_text="corrected")
    registry = {"case1":{"passage_group":"group1","split":"train"}}
    approval = dict(generation_id=identity(row), chosen_sha256=text_hash("corrected"),
                    training_permission=True, reviewer="pastor",
                    scores=dict.fromkeys(WEIGHTS,5), fatal_flags=[])
    return row, r, registry, approval

def test_export_approved_revision():
    row, r, registry, approval = fixtures()
    result = export_examples([row],[r],registry,[approval])
    assert result[0]["chosen"] == "corrected"
    assert result[0]["rejected"] == "draft"

def test_unapproved_excluded():
    row, r, registry, approval = fixtures()
    assert export_examples([row],[r],registry,[]) == []

@pytest.mark.parametrize("split", ["dev", "holdout"])
def test_nontraining_split_rejected(split):
    row, r, registry, approval = fixtures()
    registry["case1"]["split"] = split
    with pytest.raises(ValueError):
        export_examples([row],[r],registry,[approval])

def test_group_leakage_rejected():
    row, r, registry, approval = fixtures()
    registry["case2"] = {"passage_group":"group1","split":"holdout"}
    with pytest.raises(ValueError):
        export_examples([row],[r],registry,[approval])

def test_exact_text_approval_required():
    row, r, registry, approval = fixtures()
    approval["chosen_sha256"] = text_hash("other")
    with pytest.raises(ValueError):
        export_examples([row],[r],registry,[approval])

def test_training_permission_required():
    row, r, registry, approval = fixtures()
    approval["training_permission"] = False
    with pytest.raises(ValueError):
        export_examples([row],[r],registry,[approval])

def test_final_quality_gate():
    row, r, registry, approval = fixtures()
    approval["fatal_flags"] = ["fabricated_source"]
    with pytest.raises(ValueError):
        export_examples([row],[r],registry,[approval])
