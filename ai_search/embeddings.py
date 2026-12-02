"""
Sentence embeddings (Member 5: AI Semantic Search), shared by incident detection and the quick-fix assistant.

Uses the same model as CampusFix: sentence-transformers "all-MiniLM-L6-v2".
It turns a sentence into a 384-number vector; sentences with similar meaning get
similar vectors, so "Wi-Fi is down" and "can't get online" score high even with no
words in common. Similarity = cosine of the angle between two vectors (-1..1).

If sentence-transformers isn't installed (or the model can't be downloaded), we fall
back to TF-IDF vectors, so the app still works, with word-overlap similarity only.
"""
import threading

import numpy as np

MODEL_NAME = "all-MiniLM-L6-v2"

_model = None
_backend = None          # "minilm" or "tfidf", decided on first use
_lock = threading.Lock()


def _load():
    global _model, _backend
    with _lock:
        if _backend is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(MODEL_NAME)
            _backend = "minilm"
            print(f"[ai] Loaded embedding model {MODEL_NAME}", flush=True)
        except Exception as error:  # not installed, offline, etc.
            _backend = "tfidf"
            print(f"[ai] Embedding model unavailable ({error}); using TF-IDF similarity", flush=True)


def backend() -> str:
    _load()
    return _backend


def warm_up() -> None:
    """Load the model in a background thread so the first request isn't slow."""
    threading.Thread(target=_load, daemon=True).start()


def encode(texts):
    """Return L2-normalised MiniLM vectors (float32), or None in TF-IDF mode."""
    _load()
    if _backend != "minilm":
        return None
    vectors = _model.encode(list(texts), normalize_embeddings=True)
    return np.asarray(vectors, dtype="float32")


def similarities(query: str, documents):
    """Cosine similarity between one query and each document, as a numpy array."""
    documents = list(documents)
    if not documents:
        return np.zeros(0)
    vectors = encode([query] + documents)
    if vectors is not None:
        return vectors[1:] @ vectors[0]   # normalised vectors: dot product = cosine
    # Fallback: TF-IDF fitted on just these texts
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    matrix = TfidfVectorizer(ngram_range=(1, 2)).fit_transform([query] + documents)
    return cosine_similarity(matrix[0], matrix[1:])[0]
