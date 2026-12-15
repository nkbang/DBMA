"""Human-reviewed sermon quality rubric; no model or retrieval dependency."""
from __future__ import annotations

WEIGHTS = {
    "exegesis": 20, "citation": 15, "theology": 15, "research": 10,
    "homiletics": 15, "application": 10, "language": 5,
    "originality": 5, "instructions": 5,
}
FATAL_FLAGS = {
    "fabricated_source", "scripture_distortion", "unsupported_scholarly_claim",
    "doctrinal_error", "inference_as_fact",
}

def assess(scores: dict, fatal_flags: list, *, human_verified: bool = False) -> dict:
    """Each score is an integer 0–5. Missing or invalid reviews cannot pass."""
    if set(scores) != set(WEIGHTS):
        raise ValueError("All rubric dimensions are required")
    if any(type(v) is not int or not 0 <= v <= 5 for v in scores.values()):
        raise ValueError("Scores must be integers from 0 to 5")
    if not isinstance(fatal_flags, list) or any(
        not isinstance(flag, str) or flag not in FATAL_FLAGS for flag in fatal_flags
    ):
        raise ValueError("Invalid fatal flags")
    if type(human_verified) is not bool:
        raise ValueError("human_verified must be boolean")
    total = sum(WEIGHTS[k] * scores[k] for k in WEIGHTS) / 5
    status = (
        "rejected" if fatal_flags else "pending_review" if not human_verified
        else "accepted" if total >= 90 else "revise"
    )
    return {"score": total, "status": status, "fatal_flags": sorted(set(fatal_flags)),
            "human_verified": human_verified}
