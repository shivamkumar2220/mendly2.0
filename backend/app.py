"""
Mendly: campus problem reporting (Member 1: Backend & API).

Reporters (students) submit problems; resolvers (staff) work through them.
This file creates the Flask app and holds the report, dashboard and JSON API routes.
It plugs in the other members' parts:
    database_security/  accounts, role checks, CSRF, validation   (Member 3)
    ml/                 category model + urgency scoring           (Member 4)
    ai_search/          duplicate detection + quick-fix assistant  (Member 5)
    frontend/           templates and static files                 (Member 2)

Run with:  python start.py
"""
from datetime import timedelta

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for

from ai_search import assistant
from ai_search.incidents import detect_incidents
from backend import config
from backend.db import close_db, execute, query
from database_security.auth import init_auth, is_resolver, login_required, role_required
from database_security.validation import clean_text, validate_report
from ml import priority
from ml.classifier import predict_category

FRONTEND = config.ROOT / "frontend"
app = Flask(__name__, template_folder=str(FRONTEND / "templates"), static_folder=str(FRONTEND / "static"))
if not config.SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and set it.")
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

STATUSES = ["Open", "In Progress", "Resolved"]
# SQL snippet: the urgency staff chose, otherwise the system's
EFFECTIVE_LEVEL = "COALESCE(r.urgency_override, r.urgency_level)"
LEVEL_ORDER_SQL = ("CASE " + EFFECTIVE_LEVEL + " " +
                   " ".join(f"WHEN '{lvl}' THEN {i}" for i, lvl in enumerate(priority.LEVELS)) + " END")


# ---------------------------------------------------------------------------
# Values every template can use
# ---------------------------------------------------------------------------

@app.context_processor
def template_globals():
    return {"csrf_token": session.get("csrf", ""), "user": g.get("user"),
            "LEVELS": priority.LEVELS, "STATUSES": STATUSES}


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

REPORT_SELECT = f"""
    SELECT r.*, {EFFECTIVE_LEVEL} AS level,
           u.name AS reporter_name, c.name AS category, c.team AS team,
           b.name AS building, b.code AS building_code,
           a.name AS assignee_name,
           (SELECT COUNT(*) FROM metoo m WHERE m.report_id = r.id) AS metoo_count,
           (SELECT COUNT(*) FROM comments k WHERE k.report_id = r.id) AS comment_count
    FROM reports r
    JOIN users u      ON u.id = r.reporter_id
    JOIN categories c ON c.id = r.category_id
    JOIN buildings b  ON b.id = r.building_id
    LEFT JOIN users a ON a.id = r.assignee_id
"""


@app.route("/")
@login_required
def dashboard():
    # Build the WHERE clause from pieces; every value goes in `params`, never in the SQL text.
    where, params = [], []
    if not is_resolver():
        where.append("r.reporter_id = ?")       # reporters only ever see their own reports
        params.append(g.user["id"])

    f = {k: (request.args.get(k) or "").strip()[:100] for k in ("q", "status", "category", "level", "building")}
    if f["q"]:
        where.append("(r.title LIKE ? OR r.description LIKE ? OR r.room LIKE ? OR b.name LIKE ?)")
        params += [f"%{f['q']}%"] * 4
    if f["status"] in STATUSES:
        where.append("r.status = ?")
        params.append(f["status"])
    if f["level"] in priority.LEVELS:
        where.append(f"{EFFECTIVE_LEVEL} = ?")
        params.append(f["level"])
    if f["category"]:
        where.append("c.name = ?")
        params.append(f["category"])
    if f["building"].isdigit():
        where.append("b.id = ?")
        params.append(int(f["building"]))

    sql = REPORT_SELECT + (" WHERE " + " AND ".join(where) if where else "")
    reports = query(sql + f" ORDER BY {LEVEL_ORDER_SQL}, r.created_at DESC, r.id DESC", params)

    # Summary numbers for the chart, over everything this user may see (ignores filters)
    scope_sql, scope_params = ("", []) if is_resolver() else (" WHERE r.reporter_id = ?", [g.user["id"]])
    by_category = query(
        f"SELECT c.name AS label, COUNT(r.id) AS n FROM categories c "
        f"LEFT JOIN reports r ON r.category_id = c.id {scope_sql.replace('WHERE', 'AND')} "
        f"GROUP BY c.id ORDER BY n DESC, c.name", scope_params)
    open_sql = scope_sql + (" AND" if scope_sql else " WHERE") + " r.status != 'Resolved'"
    level_counts = {row["label"]: row["n"] for row in query(
        f"SELECT {EFFECTIVE_LEVEL} AS label, COUNT(*) AS n FROM reports r{open_sql} GROUP BY label",
        scope_params)}
    by_level = [{"label": lvl, "n": level_counts.get(lvl, 0)} for lvl in priority.LEVELS]
    status_counts = {row["status"]: row["n"] for row in query(
        f"SELECT status, COUNT(*) AS n FROM reports r{scope_sql} GROUP BY status", scope_params)}

    return render_template(
        "dashboard.html", reports=reports, filters=f,
        categories=query("SELECT name FROM categories ORDER BY name"),
        buildings=query("SELECT id, name FROM buildings ORDER BY name"),
        resolvers=query("SELECT id, name FROM users WHERE role = 'resolver' ORDER BY name") if is_resolver() else [],
        by_category=by_category, by_level=by_level, status_counts=status_counts,
    )


# ---------------------------------------------------------------------------
# Reporting a problem
# ---------------------------------------------------------------------------

@app.route("/reports/new", methods=["GET", "POST"])
@role_required("reporter")
def new_report():
    buildings = query("SELECT id, code, name FROM buildings ORDER BY name")
    if request.method == "POST":
        data, errors = validate_report(request.form)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("new_report.html", buildings=buildings, form=request.form,
                                   duration_choices=priority.DURATION_CHOICES), 400

        category, confidence = predict_category(data["title"], data["description"])
        cat_row = query("SELECT id FROM categories WHERE name = ?", (category,), one=True)
        result = priority.recommend_priority(data["people"], data["severity"], data["disruption"], data["hours"])
        score, level = result["total_score"], result["recommended_priority"]
        rid = execute(
            """INSERT INTO reports (reporter_id, title, building_id, room, description, people_affected,
                   severity, disruption, duration_hours, category_id, category_confidence, urgency_score, urgency_level)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (g.user["id"], data["title"], data["building_id"], data["room"], data["description"],
             data["people"], data["severity"], data["disruption"], data["hours"],
             cat_row["id"], confidence, score, level),
        )
        log_activity(rid, "created", None, f"{category} / {level}")
        return redirect(url_for("report_detail", rid=rid, new=1))

    return render_template("new_report.html", buildings=buildings, form={},
                           duration_choices=priority.DURATION_CHOICES)


def log_activity(rid, field, old, new):
    execute("INSERT INTO activity (report_id, user_id, field, old_value, new_value) VALUES (?, ?, ?, ?, ?)",
            (rid, g.user["id"], field, old, new))


def load_report_for_user(rid):
    """Fetch a report, or 404 if it doesn't exist OR this user may not see it."""
    report = query(REPORT_SELECT + " WHERE r.id = ?", (rid,), one=True)
    if report is None or (not is_resolver() and report["reporter_id"] != g.user["id"]):
        abort(404)  # 404 rather than 403, so reporters can't probe which IDs exist
    return report


@app.route("/reports/<int:rid>")
@login_required
def report_detail(rid):
    report = load_report_for_user(rid)
    comments = query("""SELECT k.body, k.created_at, u.name, u.role FROM comments k
                        JOIN users u ON u.id = k.user_id WHERE k.report_id = ? ORDER BY k.id""", (rid,))
    activity = query("""SELECT a.*, u.name FROM activity a JOIN users u ON u.id = a.user_id
                        WHERE a.report_id = ? ORDER BY a.id DESC""", (rid,))
    points = priority.score_parts(report["people_affected"], report["severity"], report["disruption"],
                                  report["duration_hours"], report["metoo_count"])
    report_text = f"{report['title']}. {report['description']}"

    # Staff: other unresolved reports in the same building that look like the same incident
    related = []
    if is_resolver():
        candidates = [dict(row) for row in query(
            """SELECT r.id, r.title || '. ' || r.description AS text, r.title, r.room, r.status
               FROM reports r WHERE r.building_id = ? AND r.id != ? AND r.status != 'Resolved'""",
            (report["building_id"], rid))]
        related = detect_incidents(report_text, candidates)

    # Reporter, right after submitting: matching self-help guides from the knowledge base
    guides = assistant.ask(report_text, use_ai=False)["guides"] if request.args.get("new") == "1" else []
    return render_template("report.html", r=report, comments=comments, activity=activity,
                           points=points, thresholds=priority.LEVEL_THRESHOLDS,
                           related=related, guides=guides, just_created=request.args.get("new") == "1",
                           resolvers=query("SELECT id, name FROM users WHERE role='resolver' ORDER BY name")
                           if is_resolver() else [])


@app.post("/reports/<int:rid>/comments")
@login_required
def add_comment(rid):
    load_report_for_user(rid)  # permission check
    errors = []
    body = clean_text(request.form, "body", "Comment", 1, 1000, errors)
    if errors:
        flash(errors[0], "error")
    else:
        execute("INSERT INTO comments (report_id, user_id, body) VALUES (?, ?, ?)", (rid, g.user["id"], body))
        flash("Comment added.", "ok")
    return redirect(url_for("report_detail", rid=rid) + "#comments")


# ---------------------------------------------------------------------------
# JSON API used by the dashboard JavaScript
# ---------------------------------------------------------------------------

@app.post("/api/reports/<int:rid>")
@role_required("resolver")
def api_update_report(rid):
    """Change status, urgency override or assignee. Body: {"field": ..., "value": ...}"""
    report = query("SELECT * FROM reports WHERE id = ?", (rid,), one=True)
    if report is None:
        return jsonify(error="Report not found"), 404
    body = request.get_json(silent=True) or {}
    field, value = body.get("field"), body.get("value")

    if field == "status":
        if value not in STATUSES:
            return jsonify(error="Invalid status"), 400
        old = report["status"]
        execute("UPDATE reports SET status = ?, updated_at = datetime('now') WHERE id = ?", (value, rid))
        message = f"Report #{rid} marked {value}"

    elif field == "urgency":
        # "auto" removes the override and goes back to the system's level
        if value != "auto" and value not in priority.LEVELS:
            return jsonify(error="Invalid urgency"), 400
        old = report["urgency_override"] or f"auto ({report['urgency_level']})"
        new_override = None if value == "auto" else value
        execute("UPDATE reports SET urgency_override = ?, updated_at = datetime('now') WHERE id = ?",
                (new_override, rid))
        value = new_override or f"auto ({report['urgency_level']})"
        message = f"Report #{rid} urgency set to {value}"

    elif field == "assignee":
        if value in ("", None):
            new_id, value = None, "Unassigned"
        else:
            row = query("SELECT id, name FROM users WHERE id = ? AND role = 'resolver'", (value,), one=True)
            if row is None:
                return jsonify(error="Assignee must be a staff member"), 400
            new_id, value = row["id"], row["name"]
        prev = query("SELECT name FROM users WHERE id = ?", (report["assignee_id"],), one=True)
        old = prev["name"] if prev else "Unassigned"
        execute("UPDATE reports SET assignee_id = ?, updated_at = datetime('now') WHERE id = ?", (new_id, rid))
        message = f"Report #{rid} assigned to {value}"

    else:
        return jsonify(error="Unknown field"), 400

    log_activity(rid, field, old, value)
    updated = query(f"SELECT {EFFECTIVE_LEVEL} AS level, r.urgency_score, r.status FROM reports r WHERE r.id = ?",
                    (rid,), one=True)
    return jsonify(ok=True, message=message, level=updated["level"],
                   score=updated["urgency_score"], status=updated["status"])


@app.get("/api/similar")
@role_required("reporter")
def api_similar():
    """
    Open reports by OTHER people in a building, so a student can say "affects me too"
    instead of filing a duplicate. Deliberately minimal: title, category and count only,
    no reporter name or description, so reporters still can't read each other's reports.
    """
    building_id = request.args.get("building_id", "")
    text = (request.args.get("text") or "").strip()[:2000]   # what the student has typed so far
    if not building_id.isdigit():
        return jsonify(items=[])
    rows = [dict(row) for row in query(
        """SELECT r.id, r.title, r.room, c.name AS category,
                  r.title || '. ' || r.description AS text,
                  (SELECT COUNT(*) FROM metoo m WHERE m.report_id = r.id) AS metoo_count,
                  EXISTS(SELECT 1 FROM metoo m WHERE m.report_id = r.id AND m.user_id = ?) AS mine
           FROM reports r JOIN categories c ON c.id = r.category_id
           WHERE r.building_id = ? AND r.status != 'Resolved' AND r.reporter_id != ?
           ORDER BY r.created_at DESC LIMIT 50""",
        (g.user["id"], int(building_id), g.user["id"]))]

    if len(text) >= 8:
        # CampusFix incident detection: same location + embedding similarity
        items = detect_incidents(text, rows)
    else:
        items = rows[:5]          # nothing typed yet: just the newest open issues here
    for item in items:
        item.pop("text", None)    # never send other students' descriptions to the browser
    return jsonify(items=items, ranked=len(text) >= 8)


@app.route("/assistant")
@login_required
def quick_fix():
    """Quick-fix assistant (RAG): semantic search over knowledge_base/, then Gemini writes the
    answer from those guides when GEMINI_API_KEY is set (ai_search/assistant.py)."""
    question = (request.args.get("q") or "").strip()[:300]
    result = assistant.ask(question) if len(question) >= 3 else None
    return render_template("assistant.html", question=question, result=result)


@app.post("/api/reports/<int:rid>/metoo")
@role_required("reporter")
def api_metoo(rid):
    """'This affects me too': adds a point to the urgency score (capped in ml/priority.py)."""
    r = query("SELECT * FROM reports WHERE id = ?", (rid,), one=True)
    if r is None or r["status"] == "Resolved" or r["reporter_id"] == g.user["id"]:
        return jsonify(error="You can't add yourself to this report"), 400
    execute("INSERT OR IGNORE INTO metoo (report_id, user_id) VALUES (?, ?)", (rid, g.user["id"]))
    count = query("SELECT COUNT(*) AS n FROM metoo WHERE report_id = ?", (rid,), one=True)["n"]
    result = priority.recommend_priority(r["people_affected"], r["severity"], r["disruption"],
                                         r["duration_hours"], count)
    execute("UPDATE reports SET urgency_score = ?, urgency_level = ? WHERE id = ?",
            (result["total_score"], result["recommended_priority"], rid))
    return jsonify(ok=True, metoo_count=count, message="Thanks, we've noted it affects you too.")


# ---------------------------------------------------------------------------
# Template helpers and error pages
# ---------------------------------------------------------------------------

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


if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=False)
