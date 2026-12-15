"""Structural citation checks; does not establish semantic support."""
import re

def citation_report(text, material_count):
    if type(material_count) is not int or material_count < 0:
        raise ValueError("Invalid material count")
    if not isinstance(text, str):
        raise ValueError("Text required")
    labels = [int(n) for n in re.findall(r"\[자료\s*([0-9]+)\]", text)]
    invalid = sorted({n for n in labels if not 1 <= n <= material_count})
    return {"cited_labels": sorted(set(labels)), "invalid_labels": invalid,
            "status": "invalid" if invalid else "unchecked" if not labels else "structural_only",
            "semantic_support_verified": False}

def revision_report(draft, revision, material_count):
    before = citation_report(draft, material_count)
    after = citation_report(revision, material_count)
    return {"draft": before, "revision": after,
            "removed_labels": sorted(set(before["cited_labels"]) - set(after["cited_labels"])),
            "added_labels": sorted(set(after["cited_labels"]) - set(before["cited_labels"])),
            "draft_chars": len(draft), "revision_chars": len(revision),
            "quality_improvement_verified": False}
