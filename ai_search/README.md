# ai_search/ (Member 5: AI Semantic Search)

| Path | What it does |
|---|---|
| `embeddings.py` | Loads MiniLM (`all-MiniLM-L6-v2`) once; TF-IDF fallback if unavailable |
| `incidents.py` | `detect_incidents(text, candidates)`: same building + similarity ≥ 0.50 "likely same", ≥ 0.35 "similar" |
| `assistant.py` | `ask(question)`: RAG. FAISS search over the guides (≥ 0.32 relevance), then Gemini writes the answer from them |
| `gemini.py` | The generation step: calls Gemini with the retrieved guides only, when `GEMINI_API_KEY` is set; falls back to the guide's steps |
| `knowledge_base/` | Troubleshooting guides in CampusFix format (`Document:`, `Category:`, `Problem:`, …) |
