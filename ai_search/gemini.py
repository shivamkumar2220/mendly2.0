"""
Gemini answer writer. The "G" in RAG.

Adapted from CampusFix rag_service.py (same prompt rules, same model, temperature 0.2).
Calls Google's REST API with the standard library, so no extra package is needed.
It's only used when GEMINI_API_KEY is set (free key: https://aistudio.google.com).

Used by:
  * the Solutions page (answer): retrieved guides + the question
  * the staff chatbot (generate, ai_search/staff_chat.py): guides, past fixes and report
    titles/descriptions/locations. Never reporter names, emails or passwords.

Safety:
  * Gemini never sees user accounts; it only gets what the caller retrieved for this question.
  * It is told to answer ONLY from that information and to say so when it doesn't cover it.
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

PROMPT = """You are Mendly, a helping assistant for campus support staff. You suggest; the staff
member decides, using their own knowledge and judgment.

Answer the staff member's question using ONLY the campus information below. Use this shape,
plain text, under about 150 words:
  Likely cause: one or two possibilities ("it may be...").
  First checks: 2 or 3 quick things to look at.
  Steps to try: at most 4 simple, safe steps.
  Then verify: how to tell it is really fixed.
  Escalate if: when to hand it to the right team.

Rules:
1. Suggest, don't command ("you could check", not "you must"). Never claim a step will
   definitely work.
2. Do not invent campus policies, procedures, names, phone numbers or locations.
3. If the guide is about the same kind of problem, use its steps even if the question mentions a
   place or detail the guide doesn't name (e.g. a hostel, a specific room, "keeps dropping").
   If the information is about a different problem altogether, say plainly that the knowledge
   base doesn't cover it and suggest escalating. Do not guess at a fix.
4. Safety first: never suggest electrical repairs, opening or dismantling equipment, or anything
   that needs a qualified technician. For sparks, shocks, burning smells, gas, smoke or spills,
   say to keep people away and contact the electrical/maintenance team or lab in-charge.
5. Escalate complex, risky or unresolved problems to the IT support team, AV / classroom
   technical team, electrical or maintenance team, lab in-charge, or a senior staff member.
   The guides were written for students: where they say "report it", read "escalate".
6. Never ask anyone to share a password.
7. Plain text only: no markdown, no asterisks, no headings.

CAMPUS INFORMATION:
{context}

STAFF QUESTION:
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
    """Solutions page: answer from the guides. Returns (answer_text, None) or (None, error)."""
    return generate(PROMPT.format(context=context, question=question))


def generate(prompt: str, max_tokens: int = 400):
    """Send one finished prompt. Returns (answer_text, None) on success or (None, short_error_message)."""
    if not enabled():
        return None, "Gemini is not configured"
    if _rate_limited():
        return None, "Too many AI requests right now"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tokens},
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
