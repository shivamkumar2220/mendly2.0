"""
Staff AI pages: Solutions assistant and the "Ask Mendly" chatbot.
"""
from flask import g, jsonify, render_template, request, url_for

from ai_search import assistant, staff_chat
from ai_search.past_fixes import find_past_fixes
from backend.app import app
from backend.queries import report_stats, resolved_reports_with_fixes, unresolved_reports
from database_security.auth import role_required


@app.route("/assistant")
@role_required("resolver")
def quick_fix():
    """Solutions (RAG): matching guides + a Gemini answer (ai_search/assistant.py),
    plus how similar reports were fixed before (ai_search/past_fixes.py)."""
    question = (request.args.get("q") or "").strip()[:300]
    result = past = None
    if len(question) >= 3:
        result = assistant.ask(question)
        past = find_past_fixes(question, resolved_reports_with_fixes())
    return render_template("assistant.html", question=question, result=result, past=past)


@app.route("/staff/chat")
@role_required("resolver")
def staff_chat_page():
    """Chatbot page. The conversation itself runs through /api/staff/chat (app.js)."""
    return render_template("staff_chat.html")


def clean_history(raw):
    """The chat history comes from the browser: keep only well-formed turns, trimmed.
    It only ever shapes this staff member's own prompt."""
    turns = raw[-12:] if isinstance(raw, list) else []
    return [{"role": t["role"], "text": t["text"][:1500]} for t in turns
            if isinstance(t, dict) and t.get("role") in ("user", "assistant") and isinstance(t.get("text"), str)]


@app.post("/api/staff/chat")
@role_required("resolver")
def api_staff_chat():
    """One chatbot turn (ai_search/staff_chat.py). Body: {"message": str, "history": [{"role", "text"}]}."""
    body = request.get_json(silent=True) or {}
    message = " ".join(str(body.get("message") or "").split())[:500]
    if len(message) < 2:
        return jsonify(error="Type a question first"), 400

    result = staff_chat.chat(message, clean_history(body.get("history")), unresolved_reports(),
                             resolved_reports_with_fixes(), report_stats()["status_counts"],
                             {"id": g.user["id"], "name": g.user["name"]})
    for source in result["sources"]:
        source["url"] = (url_for("report_detail", rid=source["id"]) if source["kind"] in ("report", "fix")
                         else url_for("quick_fix", q=source["title"]))
    return jsonify(result)
