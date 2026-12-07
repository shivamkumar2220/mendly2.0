"""
Quick-fix assistant: RAG over the troubleshooting guides.
(Adapted from CampusFix rag_service.py: MiniLM embeddings + FAISS index + 0.40 relevance
threshold, then Gemini writes the answer from the guides it is given.)

    1. Retrieval   find the guides that match the question
                   - MiniLM + FAISS when sentence-transformers is installed (local / Docker)
                   - otherwise TF-IDF over whole guides, words + character n-grams (e.g. on Vercel,
                     where the MiniLM model is too big to deploy)
    2. Generation  if GEMINI_API_KEY is set, Gemini writes a short answer using ONLY those
                   guides (ai_search/gemini.py). No key, or Gemini fails -> the guides' own
                   steps are shown, so the page always works.

Knowledge base: plain .txt files in knowledge_base/, in the CampusFix format:
    Document: <title>
    Category: <category>
    Problem: ...            Possible Causes: 1. ...
    Troubleshooting Steps: 1. ...   Escalation: ...   Important: ...
"""
import re
import threading
from pathlib import Path

import numpy as np

from ai_search import embeddings, gemini

KB_PATH = Path(__file__).resolve().parent / "knowledge_base"
SIMILARITY_THRESHOLD = 0.32       # MiniLM: below this, we say we don't know. (CampusFix used 0.40,
                                  # but short questions like "my wifi is not working" scored 0.34
                                  # for the right guide; wrong guides stay below ~0.30.)
TFIDF_THRESHOLD = 0.16            # fallback scores run lower; tuned on sample questions
CHUNK_SIZE, OVERLAP = 500, 50     # CampusFix chunking

SECTIONS = ["Problem", "Possible Causes", "Troubleshooting Steps", "Escalation", "Important"]

# Words people use for the same thing. TF-IDF only matches exact words, so both the
# guides and the question are rewritten to one shared word before matching.
SYNONYMS = [
    (r"\bwi[\s-]?fi\b|\bwireless\b|\binternet\b|\bonline\b|\bnetwork\b|\beduroam\b", "wifi"),
    (r"\blog[\s-]?in\b|\bsign[\s-]?in\b|\bpassword\b|\bportal\b", "login"),
    (r"\bprojecter\b|\bbeamer\b|\bsmart ?board\b|\bdisplay\b|\bscreen\b", "projector"),
    (r"\bcentrifuge\b|\bmicroscope\b|\boscilloscope\b|\bbalance\b|\bincubator\b|\bpipette\b"
     r"|\bspectrophotometer\b|\bmultimeter\b|\bautoclave\b|\bbunsen\b", "instrument"),
    (r"\bloo\b|\bwashroom\b|\bbathroom\b|\brestroom\b", "toilet"),
    (r"\bplug\b|\boutlet\b", "socket"),
]


def _normalise(text: str) -> str:
    text = text.lower()
    for pattern, word in SYNONYMS:
        text = re.sub(pattern, word, text)
    return text


_docs, _chunks, _index, _vectors = [], [], None, None
_tfidf, _doc_matrix = None, None
_lock = threading.Lock()


def parse_document(filename: str, text: str) -> dict:
    """Split a knowledge-base file into its title, category and sections."""
    doc = {"filename": filename, "text": text,
           "title": filename.rsplit(".", 1)[0].replace("_", " ").title(), "category": ""}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.isupper():                       # skip blank + banner lines
            continue
        key, _, rest = line.partition(":")
        if key == "Document":
            doc["title"] = rest.strip()
        elif key == "Category":
            doc["category"] = rest.strip()
        elif key in SECTIONS:
            current = key
            doc[current] = [rest.strip()] if rest.strip() else []
        elif current:
            doc[current].append(re.sub(r"^\d+[.)]\s*", "", line))   # drop "1." numbering
    return doc


def _build_index():
    """Load the guides and build the search index (once, on first question)."""
    global _index, _vectors, _tfidf, _doc_matrix
    with _lock:
        if _docs:
            return
        for path in sorted(KB_PATH.glob("*.txt")):
            doc = parse_document(path.name, path.read_text(encoding="utf-8"))
            _docs.append(doc)
            text, start = doc["text"], 0
            while start < len(text):
                _chunks.append({"doc": len(_docs) - 1, "text": text[start:start + CHUNK_SIZE]})
                start += CHUNK_SIZE - OVERLAP

        _vectors = embeddings.encode(c["text"] for c in _chunks)
        if _vectors is not None:
            try:
                import faiss                                   # same index type as CampusFix
                _index = faiss.IndexFlatIP(_vectors.shape[1])   # inner product = cosine here
                _index.add(_vectors)
            except ImportError:
                _index = None                                  # numpy search instead
            return

        # Fallback: TF-IDF over whole guides. The title and problem are repeated so they
        # weigh more than the generic "restart your device" steps every guide shares.
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import FeatureUnion
        from sklearn.preprocessing import normalize
        texts = [_normalise(" ".join([d["title"]] * 3 + d.get("Problem", []) * 2 + [d["category"]]
                          + d.get("Possible Causes", []) + d.get("Troubleshooting Steps", [])))
                 for d in _docs]
        _tfidf = FeatureUnion([
            ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")),
            ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
        ]).fit(texts)
        _doc_matrix = normalize(_tfidf.transform(texts))


def _doc_scores(question: str) -> dict:
    """Best similarity per guide: {doc index: score}."""
    if _vectors is None:                                       # TF-IDF fallback
        from sklearn.preprocessing import normalize
        q = normalize(_tfidf.transform([_normalise(question)]))
        scores = (_doc_matrix @ q.T).toarray().ravel()
        return {i: float(s) for i, s in enumerate(scores)}
    query = embeddings.encode([question])
    k = min(5, len(_chunks))
    if _index is not None:
        scores, ids = _index.search(query, k)
        pairs = [(float(s), int(i)) for s, i in zip(scores[0], ids[0]) if i != -1]
    else:
        raw = _vectors @ query[0]
        pairs = [(float(raw[i]), int(i)) for i in np.argsort(raw)[::-1][:k]]
    best = {}
    for score, idx in pairs:
        d = _chunks[idx]["doc"]
        best[d] = max(score, best.get(d, -1.0))
    return best


def retrieve(question: str, limit: int = 2) -> list:
    """Retrieval step only: the best guides above the relevance bar, each with its full "text" and "score"."""
    _build_index()
    scores = _doc_scores(question)
    bar = SIMILARITY_THRESHOLD if embeddings.backend() == "minilm" else TFIDF_THRESHOLD
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return [{**_docs[d], "score": round(s, 3)} for d, s in ranked if s >= bar][:limit]


def ask(question: str, use_ai: bool = True) -> dict:
    """
    Answer a question from the guides.
    Returns {"found", "guides": [doc + "score"], "backend", "ai_answer", "ai_error"}.
    """
    found = retrieve(question)
    guides = [{k: v for k, v in g.items() if k != "text"} for g in found]

    result = {"found": bool(guides), "guides": guides, "backend": embeddings.backend(),
              "ai_answer": None, "ai_error": None}
    if use_ai and gemini.enabled() and guides:
        # Generation step: Gemini answers using only the retrieved guides
        context = "\n\n".join(g["text"].strip() for g in found)
        result["ai_answer"], result["ai_error"] = gemini.answer(question, context)
    return result
