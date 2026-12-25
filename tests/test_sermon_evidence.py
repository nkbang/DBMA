from streamlit.testing.v1 import AppTest
from ui.components.sermon_evidence import build_packet, filter_materials, locate, identifiers


def test_filtered_packet():
    rows = [{"source_label": "a.md", "tsu_id": "T1", "author": "Owen",
             "source_title": "논문", "verse_mapping": "롬 3:24", "excerpt": "은혜\n속량",
             "document_id": "D1", "citation_id": "C1"},
            {"source_label": "b.md", "tsu_id": "T2", "excerpt": "은혜"}]
    subset = filter_materials(rows, "OWEN 롬 속량")
    assert subset == rows[:1]
    assert not filter_materials(rows, "누가")
    packet = build_packet(subset, {"T1": "내 해석", "T2": "제외"}, ["개요1"], "질문1", "비교1")
    for term in ("T1", "C1", "D1", "a.md", "논문", "질문1", "비교1", "내 해석", "개요1", "> 은혜\n> 속량"):
        assert term in packet
    assert "제외" not in packet and "b.md" not in packet
    assert identifiers({"tsu_id": "d", "document_id": "d"}) == "문서 d"


def test_context_requires_exact_words():
    assert locate("앞 은혜\n 속량 뒤", "은혜  속량") == "앞 은혜 속량 뒤"
    assert not locate("앞 은혜 뒤", "율법")
    assert not locate("앞 은혜 뒤", "")


def test_evidence_ui():
    at = AppTest.from_string("""
from ui.components.sermon_evidence import render_evidence
render_evidence(dict(materials=[dict(tsu_id='a', excerpt='은혜'),dict(tsu_id='b',excerpt='순종')], notes={}, outline_draft=[]))
""").run()
    assert not at.exception and len(at.button) == 2
    at.text_area[0].set_value("공통점 기록").run()
    at.text_input[1].set_value("순종").run()
    assert len(at.button) == 1 and at.button[0].key == "compare_b"
    at.button[0].click().run()
    assert not at.exception and at.warning
    at.text_input[1].set_value("없음").run()
    assert not at.exception and not at.get("download_button")
    assert at.text_area[0].value == "공통점 기록"


def test_source_fields_survive_transfer():
    at = AppTest.from_string("""
from ui.pages.research import _append_search_result_to_sermon_research
_append_search_result_to_sermon_research(dict(tsu_id="x", author="저자", source_title="서명",
    source_file="source.md", verse_mapping="롬 3:24", citation_id="c1"))
""", default_timeout=30).run()
    assert not at.exception
    item = at.session_state["sermon_research_selection"][0]
    assert [item[k] for k in ("author","source_title","source_label","verse_mapping","citation_id")] == [
        "저자","서명","source.md","롬 3:24","c1"]


def test_compare_matching_source(monkeypatch):
    from types import SimpleNamespace
    from ui.components import sermon_evidence
    monkeypatch.setattr(sermon_evidence, "get_document_detail",
                        lambda *args: SimpleNamespace(full_text="앞 문맥 은혜 뒤 문맥", error=None))
    at = AppTest.from_string("""
from ui.components.sermon_evidence import render_evidence
render_evidence(dict(materials=[dict(tsu_id='a', source_label='a.md', excerpt='은혜')], notes={}, outline_draft=[]))
""").run()
    at.button[0].click().run()
    assert not at.exception
    assert any("앞 문맥 은혜 뒤 문맥" in t.value for t in at.text)
