"""
Shared report queries, used by the route files.

Every value goes in the params list, never into the SQL text, so user input can't inject SQL.
"""
from flask import abort, g

from backend.db import execute, query
from database_security.auth import is_resolver
from ml import priority

STATUSES = ["Open", "In Progress", "Resolved"]
# The urgency staff chose, otherwise the system's
EFFECTIVE_LEVEL = "COALESCE(r.urgency_override, r.urgency_level)"
MOST_URGENT_FIRST = ("CASE " + EFFECTIVE_LEVEL + " " +
                     " ".join(f"WHEN '{lvl}' THEN {i}" for i, lvl in enumerate(priority.LEVELS)) + " END")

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


def find_reports(filters: dict, reporter_id=None):
    """Dashboard list: search box + dropdown filters, most urgent first.
    reporter_id limits it to one student's own reports."""
    where, params = [], []
    if reporter_id is not None:
        where.append("r.reporter_id = ?")
        params.append(reporter_id)
    if filters["q"]:
        where.append("(r.title LIKE ? OR r.description LIKE ? OR r.room LIKE ? OR b.name LIKE ?)")
        params += [f"%{filters['q']}%"] * 4
    for valid, condition, value in [
        (filters["status"] in STATUSES, "r.status = ?", filters["status"]),
        (filters["level"] in priority.LEVELS, f"{EFFECTIVE_LEVEL} = ?", filters["level"]),
        (bool(filters["category"]), "c.name = ?", filters["category"]),
        (filters["building"].isdigit(), "b.id = ?", filters["building"]),
    ]:
        if valid:
            where.append(condition)
            params.append(int(value) if condition == "b.id = ?" else value)
    sql = REPORT_SELECT + (" WHERE " + " AND ".join(where) if where else "")
    return query(sql + f" ORDER BY {MOST_URGENT_FIRST}, r.created_at DESC, r.id DESC", params)


def report_stats(reporter_id=None):
    """Chart numbers (ignoring filters): by category, unresolved by urgency, and by status."""
    only_mine = " AND r.reporter_id = ?" if reporter_id is not None else ""
    params = [reporter_id] if reporter_id is not None else []
    by_category = query(
        f"""SELECT c.name AS label, COUNT(r.id) AS n FROM categories c
            LEFT JOIN reports r ON r.category_id = c.id{only_mine}
            GROUP BY c.id ORDER BY n DESC, c.name""", params)
    levels = {row["label"]: row["n"] for row in query(
        f"SELECT {EFFECTIVE_LEVEL} AS label, COUNT(*) AS n FROM reports r "
        f"WHERE r.status != 'Resolved'{only_mine} GROUP BY label", params)}
    statuses = {s: 0 for s in STATUSES}
    statuses.update({row["status"]: row["n"] for row in query(
        f"SELECT status, COUNT(*) AS n FROM reports r WHERE 1=1{only_mine} GROUP BY status", params)})
    return {"by_category": by_category, "status_counts": statuses,
            "by_level": [{"label": lvl, "n": levels.get(lvl, 0)} for lvl in priority.LEVELS]}


def unresolved_reports(limit: int = 300):
    """Open + in-progress reports, most urgent first (for the staff chatbot)."""
    return [dict(r) for r in query(
        REPORT_SELECT + f" WHERE r.status != 'Resolved' ORDER BY {MOST_URGENT_FIRST}, r.created_at DESC LIMIT ?",
        (limit,))]


def resolved_reports_with_fixes(limit: int = 300):
    """Recent resolved reports plus their staff comments (the fix notes), for past-fix search."""
    rows = query(
        """SELECT r.id, r.title, r.title || '. ' || r.description AS text, r.room, r.updated_at,
                  b.name AS building, c.name AS category
           FROM reports r JOIN buildings b ON b.id = r.building_id
                          JOIN categories c ON c.id = r.category_id
           WHERE r.status = 'Resolved' ORDER BY r.updated_at DESC LIMIT ?""", (limit,))
    if not rows:
        return []
    ids = [row["id"] for row in rows]
    fixes = {}
    for k in query(f"""SELECT k.report_id, k.body FROM comments k JOIN users u ON u.id = k.user_id
                       WHERE u.role = 'resolver' AND k.report_id IN ({','.join('?' * len(ids))})
                       ORDER BY k.id""", ids):
        fixes.setdefault(k["report_id"], []).append(k["body"])
    return [{**dict(row), "fixes": fixes.get(row["id"], [])[-2:]} for row in rows]


def load_report_for_user(rid):
    """Fetch a report, or 404 if it doesn't exist OR this user may not see it."""
    report = query(REPORT_SELECT + " WHERE r.id = ?", (rid,), one=True)
    if report is None or (not is_resolver() and report["reporter_id"] != g.user["id"]):
        abort(404)  # 404 rather than 403, so reporters can't probe which IDs exist
    return report


def staff_members():
    return query("SELECT id, name FROM users WHERE role = 'resolver' ORDER BY name")


def log_activity(rid, field, old, new):
    execute("INSERT INTO activity (report_id, user_id, field, old_value, new_value) VALUES (?, ?, ?, ?, ?)",
            (rid, g.user["id"], field, old, new))
