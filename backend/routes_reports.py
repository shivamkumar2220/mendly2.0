"""
Report pages: dashboard, new report, report detail, comments.
"""
from flask import flash, g, redirect, render_template, request, url_for

from ai_search.incidents import detect_incidents
from backend.app import app
from backend.db import execute, query
from backend.queries import (find_reports, load_report_for_user, log_activity, report_stats,
                             staff_members)
from database_security.auth import is_resolver, login_required, role_required
from database_security.validation import clean_text, validate_report
from ml import priority
from ml.classifier import predict_category


@app.route("/")
@login_required
def dashboard():
    filters = {k: (request.args.get(k) or "").strip()[:100] for k in ("q", "status", "category", "level", "building")}
    mine = None if is_resolver() else g.user["id"]    # reporters only ever see their own reports
    return render_template(
        "dashboard.html", reports=find_reports(filters, mine), filters=filters, **report_stats(mine),
        categories=query("SELECT name FROM categories ORDER BY name"),
        buildings=query("SELECT id, name FROM buildings ORDER BY length(code), code"),
        resolvers=staff_members() if is_resolver() else [])


@app.route("/reports/new", methods=["GET", "POST"])
@role_required("reporter")
def new_report():
    buildings = query("SELECT id, code, name FROM buildings ORDER BY length(code), code")
    if request.method == "GET":
        return render_template("new_report.html", buildings=buildings, form={},
                               duration_choices=priority.DURATION_CHOICES)

    data, errors = validate_report(request.form)
    if errors:
        for e in errors:
            flash(e, "error")
        return render_template("new_report.html", buildings=buildings, form=request.form,
                               duration_choices=priority.DURATION_CHOICES), 400

    # ML picks the category; the CampusFix priority engine scores the urgency
    category, confidence = predict_category(data["title"], data["description"])
    category_id = query("SELECT id FROM categories WHERE name = ?", (category,), one=True)["id"]
    urgency = priority.recommend_priority(data["people"], data["severity"], data["disruption"], data["hours"])
    level = urgency["recommended_priority"]
    rid = execute(
        """INSERT INTO reports (reporter_id, title, building_id, room, description, people_affected,
               severity, disruption, duration_hours, category_id, category_confidence, urgency_score, urgency_level)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (g.user["id"], data["title"], data["building_id"], data["room"], data["description"],
         data["people"], data["severity"], data["disruption"], data["hours"],
         category_id, confidence, urgency["total_score"], level))
    log_activity(rid, "created", None, f"{category} / {level}")
    return redirect(url_for("report_detail", rid=rid, new=1))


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

    # Staff only: other unresolved reports in the same building that look like the same incident
    related = []
    if is_resolver():
        candidates = [dict(row) for row in query(
            """SELECT r.id, r.title || '. ' || r.description AS text, r.title, r.room, r.status
               FROM reports r WHERE r.building_id = ? AND r.id != ? AND r.status != 'Resolved'""",
            (report["building_id"], rid))]
        related = detect_incidents(f"{report['title']}. {report['description']}", candidates)

    # Solutions (guides + past fixes) are staff only, so reporters get none here
    return render_template("report.html", r=report, comments=comments, activity=activity,
                           points=points, thresholds=priority.LEVEL_THRESHOLDS,
                           related=related, guides=[], just_created=request.args.get("new") == "1",
                           resolvers=staff_members() if is_resolver() else [])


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
