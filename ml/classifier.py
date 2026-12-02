"""
Category classifier (Member 4: ML). Adapted from CampusFix main.py / app.py /predict).

CampusFix trained   TfidfVectorizer -> LogisticRegression   on 200 labelled complaints.
Mendly keeps that idea and that dataset (data/campusfix_complaints.csv), adds a second
hand-written dataset (data/complaints.csv), and adds character n-grams so typos such as
"projecter" or "wi-fi" vs "wifi" are still recognised. Run ml/evaluate.py to compare.
"""
import csv
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

HERE = Path(__file__).resolve().parent   # the ml/ folder
DATA_FILES = [
    HERE / "data" / "campusfix_complaints.csv",   # from the CampusFix project (200)
    HERE / "data" / "complaints.csv",             # written for Mendly (313)
]
MODEL_PATH = HERE / "category_model.joblib"


def build_campusfix_pipeline() -> Pipeline:
    """The original CampusFix pipeline, kept for comparison in evaluate.py."""
    return Pipeline([
        ("tfidf", TfidfVectorizer()),
        ("classifier", LogisticRegression(max_iter=1000)),
    ])


def build_pipeline() -> Pipeline:
    """The pipeline Mendly uses: word + character TF-IDF -> logistic regression."""
    features = FeatureUnion([
        ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
    ])
    return Pipeline([
        ("features", features),
        ("clf", LogisticRegression(max_iter=2000, C=10)),
    ])


def load_dataset(files=DATA_FILES):
    """Read the labelled CSV file(s) and return (texts, labels)."""
    texts, labels = [], []
    for path in files:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                texts.append(row["text"].strip())
                labels.append(row["category"].strip())
    return texts, labels


# ---- Used by the web app -------------------------------------------------

_model = None  # loaded once, then cached


def get_model() -> Pipeline:
    global _model
    if _model is None:
        if not MODEL_PATH.exists():
            raise RuntimeError("Model not trained yet. Run: python ml/train.py")
        _model = joblib.load(MODEL_PATH)
    return _model


def predict_category(title: str, description: str):
    """Predict a category from the report text. Returns (category, confidence 0-1)."""
    model = get_model()
    probabilities = model.predict_proba([f"{title}. {description}"])[0]
    best = probabilities.argmax()
    return str(model.classes_[best]), float(probabilities[best])
