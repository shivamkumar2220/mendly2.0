"""
Measure how good the category model is.

    python ml/evaluate.py

1. Held-out test: train on 80% of the data, test on the other 20% (stratified),
   then print accuracy, a per-category precision/recall/F1 report and a confusion matrix.
2. 5-fold stratified cross-validation, comparing the original CampusFix pipeline with
   the Mendly pipeline on the same data.
"""
import sys
from pathlib import Path

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.classifier import (DATA_FILES, build_campusfix_pipeline,  # noqa: E402
                           build_pipeline, load_dataset)


def main() -> None:
    texts, labels = load_dataset()
    print(f"Dataset: {len(texts)} examples from {', '.join(p.name for p in DATA_FILES)}")
    for cat in sorted(set(labels)):
        print(f"  {cat:<15} {labels.count(cat)}")

    # --- 1. Held-out test set ------------------------------------------------
    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, stratify=labels, random_state=42
    )
    model = build_pipeline().fit(X_train, y_train)
    predictions = model.predict(X_test)

    print(f"\n=== Held-out test set ({len(X_test)} examples) ===")
    print(f"Accuracy: {accuracy_score(y_test, predictions):.3f}\n")
    print(classification_report(y_test, predictions, digits=3))

    classes = [str(c) for c in model.classes_]
    print("Confusion matrix (rows = true, columns = predicted):")
    print(" " * 16 + "".join(f"{c[:12]:>14}" for c in classes))
    for cat, row in zip(classes, confusion_matrix(y_test, predictions, labels=classes)):
        print(f"{cat:<16}" + "".join(f"{n:>14}" for n in row))

    wrong = [(t, y, p) for t, y, p in zip(X_test, y_test, predictions) if y != p]
    if wrong:
        print("\nMisclassified examples:")
        for text, true, pred in wrong:
            print(f"  [{true} -> {pred}] {text}")

    # --- 2. Cross-validation: CampusFix pipeline vs Mendly pipeline -----------
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    print("\n=== 5-fold cross-validation ===")
    for name, build in [("CampusFix (word TF-IDF)", build_campusfix_pipeline),
                        ("Mendly (word + char TF-IDF)", build_pipeline)]:
        scores = cross_val_score(build(), texts, labels, cv=cv, scoring="accuracy")
        print(f"{name:<30} mean {scores.mean():.3f} (+/- {scores.std():.3f})  "
              f"folds: {' '.join(f'{s:.2f}' for s in scores)}")


if __name__ == "__main__":
    main()
