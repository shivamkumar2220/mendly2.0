# ai_search/

| Path | What it does |
|---|---|
| `embeddings.py` | Loads MiniLM (`all-MiniLM-L6-v2`) once; TF-IDF fallback if unavailable |
| `incidents.py` | `detect_incidents(text, candidates)`: same building + similarity ≥ 0.50 "likely same", ≥ 0.35 "similar" |
| `assistant.py` | `ask(question)`: RAG. FAISS search over the guides (≥ 0.32 relevance), then Gemini writes the answer from them |
| `gemini.py` | The generation step: `answer()` for the Solutions page, `generate()` for the chatbot, when `GEMINI_API_KEY` is set; falls back to the guide's steps |
| `past_fixes.py` | `find_past_fixes(question, resolved)`: resolved reports similar to the question, with their staff fix notes |
| `staff_chat.py` | `chat(...)`: the staff chatbot. Retrieves matching unresolved reports, past fixes and guides plus a live overview, then Gemini answers with the chat history |
| `knowledge_base/` | Troubleshooting guides in CampusFix format (`Document:`, `Category:`, `Problem:`, …) |
