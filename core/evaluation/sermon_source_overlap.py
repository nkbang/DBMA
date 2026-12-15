"""Local exact phrase overlap screening; not plagiarism adjudication."""
import re
import unicodedata
from collections import defaultdict

def _tokens(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())

def compare_sources(sermon, sources, *, window=12):
    if not isinstance(sermon,str) or not sermon.strip() or type(window) is not int or window < 2:
        raise ValueError("Invalid sermon or window")
    words = _tokens(sermon)
    spans = defaultdict(list)
    for i in range(len(words)-window+1):
        spans[tuple(words[i:i+window])].append(i)
    results = []
    seen = set()
    for source in sources:
        sid, text = source["id"], source["text"]
        if not isinstance(sid,str) or not sid.strip() or sid in seen or not isinstance(text,str):
            raise ValueError("Invalid or duplicate comparison source")
        seen.add(sid)
        tokens = _tokens(text)
        matched = set()
        for i in range(len(tokens)-window+1):
            for offset in spans.get(tuple(tokens[i:i+window]), []):
                matched.update(range(offset,offset+window))
        if matched:
            results.append({"source_id":sid,"matched_sermon_tokens":len(matched)})
    return {"sources_examined":len(seen),"sermon_tokens":len(words),"window_tokens":window,
            "matches":results,"status":"screened" if seen else "not_checked",
            "originality_verified":False,"human_verification_required":True}
