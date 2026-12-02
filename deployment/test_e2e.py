"""
End-to-end test (Member 6: Integration & Deployment).

Builds a throwaway database, then drives the whole app through Flask's test client:
every member's part is exercised together, as a user would.

    python deployment/test_e2e.py

Exits with code 1 if any check fails, so CI can use it.
"""
import os
import re
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use a temporary database so the real one is never touched
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

import subprocess  # noqa: E402

subprocess.check_call([sys.executable, str(ROOT / "database_security" / "setup_db.py")],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

from backend.app import app  # noqa: E402

app.testing = True
failures = []


def check(name, condition):
    print(f"  {'PASS' if condition else 'FAIL'}  {name}")
    if not condition:
        failures.append(name)


def login(email, password="mendly-demo-123"):
    c = app.test_client()
    token = re.search(r'name="csrf_token" value="([^"]+)"', c.get("/login").get_data(as_text=True)).group(1)
    r = c.post("/login", data={"email": email, "password": password, "csrf_token": token})
    page = c.get("/").get_data(as_text=True)
    csrf = re.search(r'data-csrf="([^"]+)"', page)
    return c, (csrf.group(1) if csrf else token), r.status_code


print("Accounts & security (Member 3)")
c, tok, code = login("aisha@campus.edu")
check("reporter can log in", code == 302)
check("POST without CSRF token is rejected", c.post("/reports/new", data={"title": "x"}).status_code == 400)
check("reporter cannot use staff API",
      c.post("/api/reports/2", json={"field": "status", "value": "Resolved"}, headers={"X-CSRF-Token": tok}).status_code == 403)
check("reporter cannot open another student's report", c.get("/reports/2").status_code == 404)
check("reporter cannot open admin page", c.get("/admin/users").status_code == 403)
check("anonymous user is sent to login", app.test_client().get("/").status_code == 302)

print("Report flow (Members 1, 3, 4)")
r = c.post("/reports/new", data={
    "csrf_token": tok, "title": "<script>alert(1)</script> wifi down", "building_id": "1", "room": "Room 1",
    "description": "The wireless internet keeps disconnecting in the library", "people": "120",
    "severity": "severe", "disruption": "high", "duration_hours": "48"})
check("valid report is saved", r.status_code == 302)
detail = c.get(r.headers["Location"]).get_data(as_text=True)
check("user text is escaped (no XSS)", "<script>alert" not in detail and "&lt;script&gt;" in detail)
check("ML picks category IT", 'class="chip">IT<' in detail)
check("priority engine says Critical (4+3+3+3 = 13)", 'badge lvl-critical">Critical' in detail)
check("quick-fix guide shown after submitting", "While you wait" in detail)
bad = c.post("/reports/new", data={"csrf_token": tok, "title": "x", "building_id": "999", "room": "",
                                   "description": "short", "people": "-5", "severity": "nuclear",
                                   "disruption": "x", "duration_hours": "99999"})
check("invalid input is rejected", bad.status_code == 400)

print("Semantic search (Member 5)")
c, tok, code = login("lena@campus.edu")   # the library Wi-Fi report belongs to someone else
sim =c.get("/api/similar?building_id=1&text=internet keeps dropping in the library").get_json()
check("duplicate check finds a similar open report", any("similarity" in i for i in sim["items"]))
check("other students' descriptions are not sent", all("text" not in i for i in sim["items"]))
check("quick-fix assistant answers", "Projector" in c.get("/assistant?q=projector+no+signal").get_data(as_text=True))

print("Staff dashboard (Members 1, 2)")
c, tok, code = login("ravi@campus.edu")
page = c.get("/").get_data(as_text=True)
levels = re.findall(r'<tr class="row-(\w+)" data-id=', page)
order = ["critical", "high", "medium", "low"]
check("dashboard sorted most urgent first", levels == sorted(levels, key=order.index))
res = c.post("/api/reports/3", json={"field": "status", "value": "In Progress"}, headers={"X-CSRF-Token": tok}).get_json()
check("staff can change status", res and res.get("status") == "In Progress")
res = c.post("/api/reports/3", json={"field": "urgency", "value": "Critical"}, headers={"X-CSRF-Token": tok}).get_json()
check("staff can override urgency", res and res.get("level") == "Critical")
check("invalid urgency is rejected",
      c.post("/api/reports/3", json={"field": "urgency", "value": "Mega"}, headers={"X-CSRF-Token": tok}).status_code == 400)
check("SQL injection in search is harmless", c.get("/?q=%27%20OR%201=1--").status_code == 200)

print("Login throttling (Member 3)")
codes = [login("tom@campus.edu", "wrong")[2] for _ in range(5)]
check("4th wrong password is blocked (429)", codes[3] == 429)

print(f"\n{len(failures)} failed" if failures else "\nAll checks passed")
sys.exit(1 if failures else 0)
