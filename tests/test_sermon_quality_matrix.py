import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts" / "run_sermon_quality_matrix.py"
spec = importlib.util.spec_from_file_location("sermon_matrix", PATH)
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)

def fixture(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([{"id":"synthetic-1","reference":"synthetic",
                                "scripture":"synthetic text","context":"synthetic context"}]))
    return path

def models(records):
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"models":records}).encode()
    return Response()

def test_preflight_records_model_digest(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:11434")
    monkeypatch.setattr(matrix, "urlopen", lambda *a, **kw: models([
        {"name":"writer:latest","digest":"one"},{"name":"judge:latest","digest":"two"}]))
    monkeypatch.setattr(matrix.subprocess, "check_output",
                        lambda cmd, **kw: "commit\n" if "rev-parse" in cmd else "")
    result = matrix.preflight("writer","judge",fixture(tmp_path),1)
    assert result["model_digest"] == "one"
    assert result["judge_digest"] == "two"
    assert result["case_ids"] == ["synthetic-1"]

def test_reject_remote_host(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST","https://example.com")
    monkeypatch.setattr(matrix,"urlopen",lambda *a,**kw: pytest.fail("Unexpected network call"))
    with pytest.raises(ValueError, match="Local Ollama"):
        matrix.preflight("writer",None,fixture(tmp_path),1)

def test_reject_identical_model_digest(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST","127.0.0.1:11434")
    monkeypatch.setattr(matrix,"urlopen",lambda *a,**kw: models([
        {"name":"writer:latest","digest":"one"},{"name":"judge:latest","digest":"one"}]))
    with pytest.raises(ValueError, match="identical"):
        matrix.preflight("writer","judge",fixture(tmp_path),1)

def test_reject_insufficient_cases(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST","127.0.0.1:11434")
    monkeypatch.setattr(matrix,"urlopen",lambda *a,**kw: models([
        {"name":"writer:latest","digest":"one"}]))
    with pytest.raises(ValueError, match="Insufficient"):
        matrix.preflight("writer",None,fixture(tmp_path),2)
