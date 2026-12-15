"""One bounded diagnostic-guided revision, never automatic acceptance."""
import json
from core.evaluation.sermon_homiletical_policy import POLICY
from core.evaluation.sermon_semantic_review import inspect_sermon

def revise_once(case, evidence, original, generate, judge):
    before = inspect_sermon(case, evidence, original, judge)
    if not before["findings"]:
        return {"original": original, "candidate": None, "before": before,
                "after": None, "status": "no_findings_reported",
                "quality_improvement_verified": False}
    prompt = POLICY + """\n아래 진단은 검토 대상이지 확정된 사실이 아니다.
원자료와 대조하여 필요한 수정만 반영하라. 새로운 미확인 주장을 추가하지 마라.
중심 명제와 본문의 의미를 보존하라. 완성 설교와 근거 목록만 반환하라.\n"""
    prompt += json.dumps({"case": case, "evidence": evidence, "original": original,
                          "diagnostics": before}, ensure_ascii=False)
    candidate = generate(prompt)
    if not isinstance(candidate, str) or not candidate.strip():
        raise ValueError("Empty revision")
    after = inspect_sermon(case, evidence, candidate, judge)
    return {"original": original, "candidate": candidate, "before": before,
            "after": after, "status": "pending_human_review",
            "quality_improvement_verified": False}
