"""Derive improvement priorities from validated human reviews, not AI self-scores."""
from collections import Counter
from core.evaluation.sermon_quality_review import summarize
from core.evaluation.sermon_quality_rubric import WEIGHTS

def improvement_report(rows, reviews):
    summaries = summarize(rows, reviews)  # validates linkage and scores
    from core.evaluation.sermon_quality_review import identity
    indexed = {r["generation_id"]: r for r in reviews}
    reports = []
    for summary in summaries:
        group = (summary["model"], summary["mode"], summary["revision"])
        matched = [(row, indexed[identity(row)]) for row in rows
                   if (row["model"], row["mode"], row["revision"]) == group
                   and identity(row) in indexed]
        deficits = []
        for dimension, weight in WEIGHTS.items():
            lost = [weight * (5-r["scores"][dimension])/5 for _, r in matched]
            deficits.append({"dimension": dimension,
                             "mean_points_lost": sum(lost)/len(lost) if lost else None,
                             "cases_below_3": [row["case_id"] for row, r in matched
                                               if r["scores"][dimension] < 3]})
        deficits.sort(key=lambda d: -(d["mean_points_lost"] or 0))
        fatal = Counter(flag for _, r in matched for flag in r["fatal_flags"])
        reports.append({**summary, "fatal_flag_counts": dict(fatal),
                        "quality_deficits": deficits,
                        "review_coverage": len(matched)/summary["attempted"],
                        "status": "incomplete" if len(matched) != summary["attempted"]
                                  else "reviewed",
                        "interpretation": "Observed symptoms, not established root causes."})
    return reports
