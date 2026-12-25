from unittest.mock import MagicMock

import pytest

from core import generation as gen
from ui.pages import sermon_draft as page


def test_polish_uses_supplied_passage_and_draft(monkeypatch):
    generate = MagicMock(return_value={"response": "윤문 후보"})
    monkeypatch.setattr(gen.ollama, "generate", generate)
    service = gen.SermonDraftService()
    assert service.polish_sentence("원문입니다.", "본문 11절", "원문") == "윤문 후보"
    prompt = generate.call_args.kwargs["prompt"]
    assert all(value in prompt for value in ("본문 11절", "원문입니다.", "승인 문구: 원문"))
    with pytest.raises(ValueError):
        service.polish_sentence("원문입니다.", " ")
    assert generate.call_count == 1


@pytest.mark.parametrize("choice,protected,expected", [
    ("후보 채택", "", "처음.  새 문장.\n끝."),
    ("원문 유지", "", "처음.  이전 문장.\n끝."),
    ("후보 채택", "이전", "처음.  이전 문장.\n끝."),
])
def test_review_decision(monkeypatch, choice, protected, expected):
    ui = MagicMock()
    monkeypatch.setattr(page, "st", ui)
    ui.text_area.return_value = "11절 본문"
    ui.selectbox.return_value = 1
    ui.text_input.return_value = protected
    ui.button.side_effect = lambda label, **kw: (
        label in ("윤문 후보 생성", choice) and not kw.get("disabled")
    )
    service = MagicMock()
    service.polish_sentence.return_value = "새 문장."
    state = {"expanded": {0: "처음.  이전 문장.\n끝."},
             "expanded_claim_guard": {}, "candidates": []}
    page._render_sentence_review(state, service, 0)
    assert state["expanded"][0] == expected
    assert service.review_revised_point.called == ("새 문장" in expected)


@pytest.mark.parametrize("enabled", [True, False])
def test_fidelity_trial_in_both_generation_steps(monkeypatch, enabled):
    generate = MagicMock(return_value={"response": "제목: 제목\n서론: 소개\n대지1: 본문\n결론: 결론"})
    monkeypatch.setattr(gen.ollama, "generate", generate)
    service = gen.SermonDraftService()
    service.generate_outline("주제", [], fidelity_trial=enabled)
    service.expand_point("대지", "주제", [], fidelity_trial=enabled)
    assert len(generate.call_args_list) == 2
    for call in generate.call_args_list:
        assert (gen._PASSAGE_FIDELITY in call.kwargs["prompt"]) == enabled
