"""
Incident detection (Member 5: AI Semantic Search). Adapted from CampusFix incident_detection.py).

CampusFix rule: two complaints are the same incident when they are in the same
location AND their MiniLM cosine similarity is >= 0.5.

Mendly keeps that rule as "likely the same incident" and adds a lower
"possibly related" tier, because short complaints that clearly describe the same
fault ("Wi-Fi not working" vs "internet keeps disconnecting") often score 0.3-0.5.
The location check happens in SQL (same building) before we get here.
"""
from ai_search.embeddings import similarities

SAME_INCIDENT = 0.50   # CampusFix threshold
RELATED = 0.35         # shown, but labelled as only possibly related


def detect_incidents(new_text: str, candidates, limit: int = 5):
    """
    new_text:   title + description of the new (or current) report
    candidates: dicts with at least "id" and "text", already filtered to the same building
    Returns the best matches above RELATED, most similar first, each with
    "similarity" (0-1, 3 decimals) and "match" ("same" or "related").
    """
    candidates = list(candidates)
    if not new_text.strip() or not candidates:
        return []
    scores = similarities(new_text, [c["text"] for c in candidates])
    matches = []
    for candidate, score in zip(candidates, scores):
        score = float(score)
        if score >= RELATED:
            matches.append({**candidate, "similarity": round(score, 3),
                            "match": "same" if score >= SAME_INCIDENT else "related"})
    matches.sort(key=lambda m: m["similarity"], reverse=True)
    return matches[:limit]
