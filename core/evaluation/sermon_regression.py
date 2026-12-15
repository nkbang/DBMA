"""Paired human-reviewed regression gate for a frozen holdout manifest."""
from statistics import mean
from core.evaluation.sermon_quality_review import identity, summarize
from core.evaluation.sermon_quality_rubric import WEIGHTS

def compare(baseline, candidate, baseline_reviews, candidate_reviews, holdout):
    if not isinstance(holdout, dict) or not holdout:
        raise ValueError("Frozen holdout case-id to input-hash manifest required")
    def index(rows, reviews):
        summarize(rows, reviews)
        if not rows:
            raise ValueError("Missing run")
        configs = {(r["model"], r["mode"], r["revision"]) for r in rows}
        if len(configs) != 1:
            raise ValueError("Exactly one configuration per run required")
        by_case = {r["case_id"]: r for r in rows}
        if len(by_case) != len(rows) or set(by_case) != set(holdout):
            raise ValueError("Run does not cover exactly the frozen holdout cases")
        if any(r.get("case_sha256") != holdout[k] for k, r in by_case.items()):
            raise ValueError("Case input changed")
        lookup = {r["generation_id"]: r for r in reviews}
        return {k: (r, lookup.get(identity(r))) for k, r in by_case.items()}
    old = index(baseline, baseline_reviews)
    new = index(candidate, candidate_reviews)
    blockers = []
    pairs = []
    for key in sorted(holdout):
        a, ar = old[key]
        b, br = new[key]
        if a["status"] != "pending_review" or b["status"] != "pending_review" or ar is None or br is None:
            blockers.append(f"{key}: missing successful human-reviewed pair")
            continue
        if br["fatal_flags"]:
            blockers.append(f"{key}: candidate fatal error")
        if b.get("citation_diagnostics", {}).get("invalid_labels"):
            blockers.append(f"{key}: invalid citation labels")
        if ar["status"] == "accepted" and br["status"] != "accepted":
            blockers.append(f"{key}: lost acceptance")
        for dimension in ("exegesis", "citation", "theology"):
            if br["scores"][dimension] < ar["scores"][dimension]:
                blockers.append(f"{key}: {dimension} regression")
        pairs.append({"case_id": key, "baseline": ar["score"], "candidate": br["score"],
                      "delta": br["score"] - ar["score"],
                      "dimension_deltas": {d: br["scores"][d]-ar["scores"][d] for d in WEIGHTS}})
    delta = mean(p["delta"] for p in pairs) if pairs else None
    candidate_mean = mean(p["candidate"] for p in pairs) if pairs else None
    if len(pairs) != len(holdout) or delta is None or delta < 0:
        blockers.append("Incomplete pairs or negative mean score change")
    if candidate_mean is None or candidate_mean < 90:
        blockers.append("Candidate mean below 90")
    return {"status": "blocked" if blockers else "eligible_for_manual_review",
            "holdout_count": len(holdout), "paired_count": len(pairs),
            "mean_delta": delta, "candidate_mean": candidate_mean,
            "blockers": blockers, "pairs": pairs, "automatic_release": False}
