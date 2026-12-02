# ml/ (Member 4: ML: Classification & Urgency)

| Path | What it does |
|---|---|
| `classifier.py` | Word + char TF-IDF → logistic regression; `predict_category(title, description)` |
| `train.py` | Trains on `data/` and saves `category_model.joblib`: `python ml/train.py` |
| `evaluate.py` | Held-out test, per-category report, confusion matrix, 5-fold CV vs the CampusFix baseline: `python ml/evaluate.py` |
| `priority.py` | CampusFix priority engine: `recommend_priority(students, severity, impact, hours, metoo)` |
| `data/` | Training data: `campusfix_complaints.csv` (200) + `complaints.csv` (313) |
