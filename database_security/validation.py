"""
Server-side input validation (Member 3: Database & Security).

Never trust the browser: lengths, allowed values and number ranges are all
checked here, and checked again by the CHECK constraints in schema.sql.
"""
from backend.db import query
from ml import priority


def clean_text(form, name, label, min_len, max_len, errors):
    """Strip a text field and check its length; adds a message to `errors` if wrong."""
    value = (form.get(name) or "").strip()
    if not (min_len <= len(value) <= max_len):
        errors.append(f"{label} must be {min_len}-{max_len} characters.")
    return value


def validate_report(form):
    """Check every field of the report form. Returns (data, errors)."""
    errors = []
    data = {
        "title": clean_text(form, "title", "Title", 5, 120, errors),
        "room": clean_text(form, "room", "Room / spot", 1, 80, errors),
        "description": clean_text(form, "description", "Description", 10, 2000, errors),
        "severity": form.get("severity", ""),
        "disruption": form.get("disruption", ""),   # academic impact
    }
    try:
        data["people"] = int(form.get("people", ""))
        if not 1 <= data["people"] <= 100000:
            raise ValueError
    except ValueError:
        errors.append("People affected must be a whole number from 1 to 100000.")
    try:
        data["building_id"] = int(form.get("building_id", ""))
        if not query("SELECT 1 FROM buildings WHERE id = ?", (data["building_id"],), one=True):
            raise ValueError
    except ValueError:
        errors.append("Please choose a building from the list.")
    try:
        data["hours"] = float(form.get("duration_hours", ""))
        if not 0 <= data["hours"] <= priority.MAX_HOURS:
            raise ValueError
    except ValueError:
        errors.append("Please choose how long it has been going on.")
    if data["severity"] not in priority.SEVERITY_POINTS:
        errors.append("Please choose how serious it is.")
    if data["disruption"] not in priority.IMPACT_POINTS:
        errors.append("Please choose how much it disrupts classes or study.")
    return data, errors
