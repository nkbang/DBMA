import hashlib
import json
from types import SimpleNamespace
import pytest
from core.evaluation.sermon_evidence_manifest import evidence_manifest
from core.evaluation.sermon_independent_judge import evaluate
from core.evaluation.sermon_quality_rubric import WEIGHTS

def test_manifest_exact_content_and_id():
    c = SimpleNamespace(tsu_id="TSU-001", content="원문", metadata={"title":"Book","document_id":"D1"})
    entry = evidence_manifest([c])[0]
    assert entry["label"] == 1
    assert entry["tsu_id"] == "TSU-001"
    assert entry["document_id"] == "D1"
    assert entry["content_sha256"] == hashlib.sha256("원문".encode()).hexdigest()
    assert entry["original_source_verified"] is False

def test_missing_tsu_id_rejected():
    with pytest.raises(ValueError):
        evidence_manifest([SimpleNamespace(tsu_id="", content="text", metadata={})])

def test_distinct_judge_never_grants_approval():
    result = evaluate({}, [], "sermon", lambda p: json.dumps({
        "scores":dict.fromkeys(WEIGHTS,5), "fatal_flags":[], "rationale":"checked"}),
        generator_model="a", judge_model="b")
    assert result["score"] == 100
    assert result["status"] == "pending_review"
    assert result["human_verified"] is False

def test_same_model_rejected():
    with pytest.raises(ValueError):
        evaluate({}, [], "sermon", lambda p: pytest.fail("unexpected call"),
                 generator_model="a", judge_model="a")

def test_malformed_judge_output_rejected():
    with pytest.raises(ValueError):
        evaluate({}, [], "sermon", lambda p: "not JSON", generator_model="a", judge_model="b")

def test_fatal_judge_diagnostic():
    result = evaluate({}, [], "sermon", lambda p: json.dumps({
        "scores":dict.fromkeys(WEIGHTS,5), "fatal_flags":["fabricated_source"], "rationale":"checked"}),
        generator_model="a", judge_model="b")
    assert result["status"] == "rejected"
    assert result["human_verified"] is False
