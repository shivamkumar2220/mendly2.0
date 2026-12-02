"""
Train the category model on all labelled data and save it to ml/category_model.joblib.

    python ml/train.py
"""
import sys
from pathlib import Path

import joblib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.classifier import MODEL_PATH, build_pipeline, load_dataset  # noqa: E402


def train() -> None:
    texts, labels = load_dataset()
    model = build_pipeline()
    model.fit(texts, labels)  # final model uses ALL the data; evaluate.py measures quality
    joblib.dump(model, MODEL_PATH)
    print(f"Trained on {len(texts)} examples, classes: {[str(c) for c in model.classes_]}")
    print(f"Saved model to {MODEL_PATH}")


if __name__ == "__main__":
    train()
