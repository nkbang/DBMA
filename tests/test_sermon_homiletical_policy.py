from core.evaluation.sermon_homiletical_policy import POLICY, REVIEW_POLICY
from core.evaluation.sermon_passage_pipeline import run_pipeline
from core.evaluation.sermon_repetition import repetition_report

def test_shared_policy_applies_to_all_stages():
    prompts = []
    def generate(prompt):
        prompts.append(prompt)
        return "synthetic result"
    run_pipeline({"reference":"test","scripture":"test text","context":"test context"},
                 "synthetic evidence", generate)
    assert len(prompts) == 5
    assert all(POLICY in p for p in prompts)
    assert [REVIEW_POLICY in p for p in prompts] == [False,False,True,False,True]

def test_exact_repetition_detected_without_semantic_claim():
    sentence = "하나의 중심 메시지를 본문의 문맥 안에서 충실하게 전달합니다."
    report = repetition_report(sentence + "\n" + sentence)
    assert report["repeated_units"] == 1
    assert report["exact_duplicates"][0]["occurrences"] == 2
    assert report["semantic_repetition_verified"] is False

def test_unique_text_and_short_refrain():
    report = repetition_report("아멘\n아멘\n서로 다른 충분한 길이의 문장을 검사 대상으로 사용합니다.")
    assert report["repeated_units"] == 0
