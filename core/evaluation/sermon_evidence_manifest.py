"""Capture the exact numbered TSU evidence supplied to the sermon model."""
import hashlib
import json

def evidence_manifest(candidates):
    rows = []
    for n, candidate in enumerate(candidates, 1):
        tsu_id = candidate.tsu_id
        if not isinstance(tsu_id, str) or not tsu_id.strip():
            raise ValueError("Missing TSU identifier")
        meta = candidate.metadata
        content = candidate.content
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Missing TSU content")
        provenance = meta.get("source_provenance") or {}
        rows.append({"label": n, "tsu_id": tsu_id,
                     "document_id": meta.get("document_id"),
                     "title": meta.get("title"), "author": meta.get("author"),
                     "source_file": meta.get("source_file"),
                     "logos_location": provenance.get("logos_location"),
                     "content_sha256": hashlib.sha256(content.encode()).hexdigest(),
                     "metadata": json.loads(json.dumps(meta, ensure_ascii=False, default=str)),
                     "content": content, "original_source_verified": False})
    return rows
