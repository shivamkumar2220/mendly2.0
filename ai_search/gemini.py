"""
Gemini answer writer (Member 5: AI Semantic Search). The "G" in RAG.

Adapted from CampusFix rag_service.py (same prompt rules, same model, temperature 0.2).
Calls Google's REST API with the standard library, so no extra package is needed.
It's only used when GEMINI_API_KEY is set (free key: https://aistudio.google.com).

Safety:
  * Gemini only sees the retrieved guides + the question, never user accounts or reports.
  * It is told to answer ONLY from those guides and to say so when they don't cover it.
  * Any error (no internet, quota used up, bad key) returns None, and the page falls back
    to showing the guide's own steps.
"""
import json
import time
import urllib.error
import urllib.request

from backend import config

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT_SECONDS = 15
MAX_PER_MINUTE = 10          # protects the free quota from one busy page

_recent_calls = []

PROMPT = """You are Mendly, a campus support assistant.

Answer the student's question using ONLY the campus information below.

Rules:
1. Do not invent campus policies, procedures, phone numbers or locations.
2. If the guide is about the same kind of problem, use its steps even if the student mentions a
   place or detail the guide doesn't name (e.g. a hostel, a specific room, "keeps dropping").
   Only if the information is about a different problem altogether, say so in one sentence and
   suggest reporting it.
3. Give short, simple, numbered steps (at most 6), then one line on when to report it.
4. Never ask students to share their passwords.
5. Plain text only: no markdown, no asterisks, no headings.

CAMPUS INFORMATION:
{context}

STUDENT QUESTION:
{question}
"""


def enabled() -> bool:
    return bool(config.GEMINI_API_KEY)


def _rate_limited() -> bool:
    now = time.time()
    while _recent_calls and now - _recent_calls[0] > 60:
        _recent_calls.pop(0)
    if len(_recent_calls) >= MAX_PER_MINUTE:
        return True
    _recent_calls.append(now)
    return False


def answer(question: str, context: str):
    """Return (answer_text, None) on success or (None, short_error_message)."""
    if not enabled():
        return None, "Gemini is not configured"
    if _rate_limited():
        return None, "Too many AI requests right now"
    body = json.dumps({
        "contents": [{"parts": [{"text": PROMPT.format(context=context, question=question)}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 400},
    }).encode("utf-8")
    request = urllib.request.Request(
        API_URL.format(model=config.GEMINI_MODEL), data=body, method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": config.GEMINI_API_KEY},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        text = text.replace("**", "").replace("##", "")      # in case it still uses markdown
        return (text or None), (None if text else "Empty answer")
    except urllib.error.HTTPError as error:
        print(f"[gemini] HTTP {error.code}: {error.read()[:300]!r}", flush=True)
        return None, f"Gemini error {error.code}"
    except Exception as error:  # timeout, no internet, unexpected response shape
        print(f"[gemini] {type(error).__name__}: {error}", flush=True)
        return None, "Gemini unavailable"
