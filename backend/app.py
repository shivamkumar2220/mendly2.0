"""
Mendly: campus problem reporting.

This file only creates and configures the Flask app. The routes live next to it:
    backend/routes_reports.py   dashboard, new report, report page, comments
    backend/routes_api.py       JSON API for app.js (staff updates, duplicate check, "affects me too")
    backend/routes_ai.py        staff Solutions page and the "Ask Mendly" chatbot
    backend/queries.py          shared report SQL

It plugs in the other parts:
    database_security/  accounts, role checks, CSRF, validation
    ml/                 category model + urgency scoring
    ai_search/          duplicate detection, solutions, chatbot
    frontend/           templates and static files

Run with:  python start.py
"""
from datetime import timedelta

from flask import Flask, g, jsonify, render_template, request, session

from backend import config
from backend.db import close_db
from backend.queries import STATUSES
from database_security.auth import init_auth
from ml import priority

if not config.SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and set it.")

FRONTEND = config.ROOT / "frontend"
app = Flask(__name__, template_folder=str(FRONTEND / "templates"), static_folder=str(FRONTEND / "static"))
app.config.update(
    SECRET_KEY=config.SECRET_KEY,               # signs the session cookie
    SESSION_COOKIE_HTTPONLY=True,               # JavaScript cannot read the cookie
    SESSION_COOKIE_SAMESITE="Lax",              # not sent on cross-site POSTs
    SESSION_COOKIE_SECURE=config.COOKIE_SECURE,  # HTTPS only, when enabled
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=64 * 1024,               # no huge request bodies
)
app.teardown_appcontext(close_db)
init_auth(app)   # user loading, CSRF, security headers, login/register/admin pages


@app.context_processor
def template_globals():
    return {"csrf_token": session.get("csrf", ""), "user": g.get("user"),
            "LEVELS": priority.LEVELS, "STATUSES": STATUSES}


@app.template_filter("shortdate")
def shortdate(value: str) -> str:
    return (value or "")[:16]  # 'YYYY-MM-DD HH:MM' (stored in UTC)


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(429)
def error_page(err):
    if request.path.startswith("/api/"):
        return jsonify(error=err.description), err.code
    return render_template("error.html", err=err), err.code


# The route files add their pages to `app`, so they are imported last.
from backend import routes_ai, routes_api, routes_reports  # noqa: E402,F401

if __name__ == "__main__":   # python -m backend.app (start.py is the usual way)
    from backend.app import app as routed_app   # the copy the route files registered on
    routed_app.run(host=config.HOST, port=config.PORT, debug=False)
