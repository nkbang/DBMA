"""Offline human review and correction records for full sermon experiments."""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from statistics import mean

from core.evaluation.sermon_quality_rubric import assess

def identity(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode()).hexdigest()

def review(row, *, scores, fatal_flags, reviewer, notes, revised_text="",
           editing_seconds=None, adopted=False):
    if row.get("status") != "pending_review" or not row.get("generated_text"):
        raise ValueError("Only completed generations can be reviewed")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("Reviewer required")
    if not isinstance(notes, str) or not notes.strip():
        raise ValueError("Review rationale required")
    if not isinstance(revised_text, str):
        raise ValueError("Revised text must be a string")
    if editing_seconds is not None and (type(editing_seconds) not in (int, float)
            or not math.isfinite(editing_seconds) or editing_seconds < 0):
        raise ValueError("Invalid editing time")
    if type(adopted) is not bool:
        raise ValueError("Adoption must be boolean")
    result = assess(scores, fatal_flags, human_verified=True)
    if adopted and result["status"] != "accepted" and not revised_text.strip():
        raise ValueError("Nonaccepted output requires a revision for adoption")
    return {"generation_id": identity(row), "reviewer": reviewer,
            "notes": notes, "scores": scores, **result,
            "revised_text": revised_text, "editing_seconds": editing_seconds,
            "adopted": adopted}

def summarize(rows, reviews):
    indexed = {}
    for item in reviews:
        key = item["generation_id"]
        if key in indexed:
            raise ValueError("Duplicate review")
        indexed[key] = item
    ids = [identity(row) for row in rows]
    if len(set(ids)) != len(ids) or set(indexed) - set(ids):
        raise ValueError("Duplicate generation or unmatched review")
    groups = {}
    for row, key in zip(rows, ids):
        group = (row["model"], row["mode"], row["revision"])
        groups.setdefault(group, []).append((row, indexed.get(key)))
    output = []
    for group, items in sorted(groups.items()):
        reviewed = [r for _, r in items if r is not None]
        for row, r in items:
            if r is not None:
                expected = review(row, scores=r["scores"], fatal_flags=r["fatal_flags"],
                                  reviewer=r["reviewer"], notes=r["notes"],
                                  revised_text=r["revised_text"],
                                  editing_seconds=r["editing_seconds"], adopted=r["adopted"])
                if expected != r:
                    raise ValueError("Invalid review record")
        counts = Counter(r["status"] if r else
                         ("error" if row["status"] == "error" else "pending_review")
                         for row, r in items)
        times = [r["editing_seconds"] for r in reviewed if r["editing_seconds"] is not None]
        output.append({"model": group[0], "mode": group[1], "revision": group[2],
                       "attempted": len(items), "reviewed": len(reviewed),
                       "counts": dict(counts),
                       "mean_reviewed_score": mean(r["score"] for r in reviewed) if reviewed else None,
                       "accepted_per_attempt": counts["accepted"] / len(items),
                       "adopted_per_review": sum(r["adopted"] for r in reviewed) / len(reviewed) if reviewed else None,
                       "mean_editing_seconds": mean(times) if times else None})
    return output
