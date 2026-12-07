"""
JSON API used by app.js: staff updates, duplicate check, "affects me too".
"""
from flask import g, jsonify, request

from ai_search.incidents import detect_incidents
from backend.app import app
from backend.db import execute, query
from backend.queries import EFFECTIVE_LEVEL, STATUSES, log_activity
from database_security.auth import role_required
from ml import priority


class BadValue(Exception):
    """An invalid value from the browser; becomes a 400 with this message."""


def set_status(report, value):
    if value not in STATUSES:
        raise BadValue("Invalid status")
    execute("UPDATE reports SET status = ?, updated_at = datetime('now') WHERE id = ?", (value, report["id"]))
    return report["status"], value, f"marked {value}"


def set_urgency(report, value):
    # "auto" removes the override and goes back to the system's level
    if value != "auto" and value not in priority.LEVELS:
        raise BadValue("Invalid urgency")
    auto = f"auto ({report['urgency_level']})"
    override = None if value == "auto" else value
    execute("UPDATE reports SET urgency_override = ?, updated_at = datetime('now') WHERE id = ?",
            (override, report["id"]))
    return report["urgency_override"] or auto, override or auto, f"urgency set to {override or auto}"


def set_assignee(report, value):
    staff = None
    if value not in ("", None):
        staff = query("SELECT id, name FROM users WHERE id = ? AND role = 'resolver'", (value,), one=True)
        if staff is None:
            raise BadValue("Assignee must be a staff member")
    prev = query("SELECT name FROM users WHERE id = ?", (report["assignee_id"],), one=True)
    execute("UPDATE reports SET assignee_id = ?, updated_at = datetime('now') WHERE id = ?",
            (staff["id"] if staff else None, report["id"]))
    name = staff["name"] if staff else "Unassigned"
    return (prev["name"] if prev else "Unassigned"), name, f"assigned to {name}"


UPDATERS = {"status": set_status, "urgency": set_urgency, "assignee": set_assignee}


@app.post("/api/reports/<int:rid>")
@role_required("resolver")
def api_update_report(rid):
    """Change status, urgency override or assignee. Body: {"field": ..., "value": ...}"""
    report = query("SELECT * FROM reports WHERE id = ?", (rid,), one=True)
    if report is None:
        return jsonify(error="Report not found"), 404
    body = request.get_json(silent=True) or {}
    field = body.get("field")
    if field not in UPDATERS:
        return jsonify(error="Unknown field"), 400
    try:
        old, new, what = UPDATERS[field](report, body.get("value"))
    except BadValue as error:
        return jsonify(error=str(error)), 400

    log_activity(rid, field, old, new)
    updated = query(f"SELECT {EFFECTIVE_LEVEL} AS level, r.urgency_score, r.status FROM reports r WHERE r.id = ?",
                    (rid,), one=True)
    return jsonify(ok=True, message=f"Report #{rid} {what}", level=updated["level"],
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

    ranked = len(text) >= 8
    # CampusFix incident detection (same location + embedding similarity), or just the newest 5
    items = detect_incidents(text, rows) if ranked else rows[:5]
    for item in items:
        item.pop("text", None)    # never send other students' descriptions to the browser
    return jsonify(items=items, ranked=ranked)


@app.post("/api/reports/<int:rid>/metoo")
@role_required("reporter")
def api_metoo(rid):
    """'This affects me too': adds a point to the urgency score (capped in ml/priority.py)."""
    r = query("SELECT * FROM reports WHERE id = ?", (rid,), one=True)
    if r is None or r["status"] == "Resolved" or r["reporter_id"] == g.user["id"]:
        return jsonify(error="You can't add yourself to this report"), 400
    execute("INSERT OR IGNORE INTO metoo (report_id, user_id) VALUES (?, ?)", (rid, g.user["id"]))
    count = query("SELECT COUNT(*) AS n FROM metoo WHERE report_id = ?", (rid,), one=True)["n"]
    urgency = priority.recommend_priority(r["people_affected"], r["severity"], r["disruption"],
                                          r["duration_hours"], count)
    execute("UPDATE reports SET urgency_score = ?, urgency_level = ? WHERE id = ?",
            (urgency["total_score"], urgency["recommended_priority"], rid))
    return jsonify(ok=True, metoo_count=count, message="Thanks, we've noted it affects you too.")
