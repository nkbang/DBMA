"""Conservative surface repetition diagnostics, not semantic quality proof."""
import re
import unicodedata
from collections import Counter

def repetition_report(text):
    if not isinstance(text,str) or not text.strip():
        raise ValueError("Nonempty text required")
    units = re.split(r"\n+|(?<=[.!?。])\s+",text)
    normalized = []
    for unit in units:
        key = re.sub(r"\s+"," ",unicodedata.normalize("NFKC",unit)).strip()
        if len(key) >= 20:
            normalized.append(key)
    counts = Counter(normalized)
    duplicates = [{"text":key,"occurrences":count} for key,count in counts.items() if count>1]
    return {"eligible_units":len(normalized),
            "repeated_units":sum(d["occurrences"]-1 for d in duplicates),
            "exact_duplicates":duplicates,
            "semantic_repetition_verified":False,
            "human_verification_required":True}
