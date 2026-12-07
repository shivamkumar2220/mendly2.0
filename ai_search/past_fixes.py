"""
Past fixes, staff only.

Retrieval over reports that were already resolved: "how did we fix this last time?"
The staff comments on a resolved report are its fix notes, e.g.
"Boiler thermostat replaced. Hot water should be back."

    question -> same embeddings as the guides (MiniLM, or TF-IDF fallback)
             -> resolved reports whose title + description are similar
             -> show their staff comments as the fix

Privacy: this only runs for staff (resolvers), who can already open every report.
On the Solutions page nothing here is sent to Gemini. The staff chatbot (staff_chat.py) does send
the matched titles, locations and fix notes, never reporter names.
"""
from ai_search import embeddings

MINILM_THRESHOLD = 0.40   # a little stricter than the guides: a wrong "fix" wastes a trip
TFIDF_THRESHOLD = 0.15    # fallback scores run lower
LIMIT = 3


def find_past_fixes(question: str, resolved, limit: int = LIMIT):
    """
    question: what the staff member typed
    resolved: dicts with "id", "text" (title + description) and "fixes" (list of staff comments)
    Returns the best matches, most similar first, each with "similarity" (0-1, 3 decimals).
    """
    resolved = [r for r in resolved if r.get("fixes")]
    if not question.strip() or not resolved:
        return []
    bar = MINILM_THRESHOLD if embeddings.backend() == "minilm" else TFIDF_THRESHOLD
    scores = embeddings.similarities(question, [r["text"] for r in resolved])
    matches = [{**r, "similarity": round(float(s), 3)} for r, s in zip(resolved, scores) if s >= bar]
    matches.sort(key=lambda m: m["similarity"], reverse=True)
    for m in matches:
        m.pop("text", None)
    return matches[:limit]
