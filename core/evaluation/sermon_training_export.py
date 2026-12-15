"""Opt-in local training export. Human approval applies to the exact chosen text.
Use a reviewed passage-group registry covering all source sermon records.
"""
import hashlib
from core.evaluation.sermon_quality_review import identity, summarize
from core.evaluation.sermon_quality_rubric import assess

def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def export_examples(rows, reviews, registry, approvals):
    summarize(rows, reviews)
    if not isinstance(registry, dict) or not registry:
        raise ValueError("Reviewed split registry required")
    group_splits = {}
    for case_hash, entry in registry.items():
        group, split = entry["passage_group"], entry["split"]
        if not isinstance(group, str) or not group.strip() or split not in {"train", "dev", "holdout"}:
            raise ValueError("Invalid split registry entry")
        if group in group_splits and group_splits[group] != split:
            raise ValueError("Passage group crosses splits")
        group_splits[group] = split
    indexed = {identity(row): row for row in rows}
    approved = {}
    for item in approvals:
        key = item["generation_id"]
        if key in approved or key not in indexed:
            raise ValueError("Duplicate or unmatched approval")
        approved[key] = item
    examples = []
    for review in reviews:
        key = review["generation_id"]
        if key not in approved:
            continue
        row, approval = indexed[key], approved[key]
        entry = registry.get(row.get("case_sha256"))
        if entry is None or entry["split"] != "train":
            raise ValueError("Approved example is not in the training split")
        chosen = review["revised_text"].strip() or row["generated_text"]
        if approval["chosen_sha256"] != text_hash(chosen):
            raise ValueError("Approval does not match exact chosen text")
        if approval.get("training_permission") is not True:
            raise ValueError("Explicit training permission required")
        reviewer = approval.get("reviewer")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("Final reviewer required")
        if assess(approval["scores"], approval["fatal_flags"],
                  human_verified=True)["status"] != "accepted":
            raise ValueError("Chosen text must pass its own quality review")
        examples.append({"generation_id":key, "case_sha256":row["case_sha256"],
                         "passage_group":entry["passage_group"], "chosen":chosen,
                         "rejected":row["generated_text"] if chosen != row["generated_text"]
                                    and review["status"] != "accepted" else None,
                         "correction_notes":review["notes"],
                         "chosen_sha256":approval["chosen_sha256"]})
    return examples
