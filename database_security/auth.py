"""
Accounts and security (Member 3: Database & Security).

Everything that decides WHO may do WHAT lives here:
  * loading the logged-in user from the signed session cookie
  * CSRF protection on every POST
  * security headers (Content-Security-Policy etc.)
  * role checks: login_required, role_required, admin_required
  * login throttling (slows down password guessing)
  * the login / register / logout / admin account pages

backend/app.py calls init_auth(app) once, and imports the decorators.
"""
import secrets
import time
from functools import wraps

from flask import (abort, flash, g, jsonify, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from backend.db import execute, query
from database_security.validation import clean_text

# ---------------------------------------------------------------------------
# Role checks, done on the server for every protected route
# ---------------------------------------------------------------------------


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify(error="Not logged in"), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not g.user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def is_resolver() -> bool:
    return g.user is not None and g.user["role"] == "resolver"


# ---------------------------------------------------------------------------
# Login throttling: after a few failures, each extra failure doubles the wait
# ---------------------------------------------------------------------------

FREE_ATTEMPTS = 3        # failures allowed before any delay
BASE_DELAY = 5           # seconds after the first delayed failure
MAX_DELAY = 15 * 60      # never more than 15 minutes
RESET_AFTER = 60 * 60    # forget failures after an hour of quiet

# Compared against when the email is unknown, so the response takes the same
# time whether or not the account exists.
DUMMY_HASH = generate_password_hash("not-a-real-password")


def throttle_keys(email: str):
    return [f"email:{email.lower()}", f"ip:{request.remote_addr}"]


def seconds_until_allowed(email: str) -> int:
    now, wait = time.time(), 0
    for key in throttle_keys(email):
        row = query("SELECT failures, last_failure FROM login_attempts WHERE key = ?", (key,), one=True)
        if not row or now - row["last_failure"] > RESET_AFTER or row["failures"] < FREE_ATTEMPTS:
            continue
        delay = min(BASE_DELAY * 2 ** (row["failures"] - FREE_ATTEMPTS), MAX_DELAY)
        wait = max(wait, int(row["last_failure"] + delay - now) + 1)
    return max(wait, 0)


def record_failure(email: str) -> None:
    now = time.time()
    for key in throttle_keys(email):
        execute(
            """INSERT INTO login_attempts (key, failures, last_failure) VALUES (?, 1, ?)
               ON CONFLICT(key) DO UPDATE SET
                 failures = CASE WHEN ? - last_failure > ? THEN 1 ELSE failures + 1 END,
                 last_failure = excluded.last_failure""",
            (key, now, now, RESET_AFTER),
        )


def clear_failures(email: str) -> None:
    execute("DELETE FROM login_attempts WHERE key = ?", (f"email:{email.lower()}",))


# ---------------------------------------------------------------------------
# Hooking it all into the Flask app
# ---------------------------------------------------------------------------

def init_auth(app) -> None:
    """Register the request hooks and the account pages on the app."""

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        uid = session.get("uid")
        if uid:
            g.user = query("SELECT id, email, name, role, is_admin FROM users WHERE id = ?", (uid,), one=True)
            if g.user is None:          # account was deleted
                session.clear()

        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        # Every state-changing request must carry the token from the session.
        if request.method == "POST":
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
            if not secrets.compare_digest(sent, session["csrf"]):
                abort(400, "Invalid or missing CSRF token. Reload the page and try again.")

    @app.after_request
    def security_headers(resp):
        # Only our own scripts/styles may run: an injected <script> would be blocked.
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' https://fonts.googleapis.com; img-src 'self' data:; "
            "font-src https://fonts.gstatic.com; frame-ancestors 'none'; form-action 'self'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = (request.form.get("email") or "").strip()[:254]
            password = (request.form.get("password") or "")[:200]
            wait = seconds_until_allowed(email)
            if wait:
                flash(f"Too many failed attempts. Try again in {wait} seconds.", "error")
                return render_template("login.html", email=email), 429

            user = query("SELECT id, password_hash FROM users WHERE email = ?", (email,), one=True)
            ok = check_password_hash(user["password_hash"] if user else DUMMY_HASH, password)
            if user and ok:
                clear_failures(email)
                session.clear()                        # fresh session on login
                session.permanent = True
                session["uid"] = user["id"]
                nxt = request.args.get("next", "")
                # only allow local redirects (no //evil.com)
                return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))
            record_failure(email)
            flash("Wrong email or password.", "error")
            return render_template("login.html", email=email), 401
        return render_template("login.html", email="")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        """Self sign-up always creates a reporter. Resolvers are created by an admin."""
        if g.user:
            return redirect(url_for("dashboard"))
        form = request.form
        if request.method == "POST":
            errors = []
            name = clean_text(form, "name", "Name", 2, 80, errors)
            email = clean_text(form, "email", "Email", 5, 254, errors).lower()
            password = form.get("password") or ""
            if "@" not in email or " " in email:
                errors.append("Please enter a valid email address.")
            if not 8 <= len(password) <= 200:
                errors.append("Password must be at least 8 characters.")
            if not errors and query("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
                errors.append("An account with that email already exists.")
            if not errors:
                uid = execute("INSERT INTO users (email, name, password_hash, role) VALUES (?, ?, ?, 'reporter')",
                              (email, name, generate_password_hash(password)))
                session.clear()
                session.permanent = True
                session["uid"] = uid
                flash("Welcome to Mendly! Report your first problem below.", "ok")
                return redirect(url_for("new_report"))
            for e in errors:
                flash(e, "error")
        return render_template("register.html", form=form)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/admin/users", methods=["GET", "POST"])
    @admin_required
    def admin_users():
        """Create accounts: the only way to get a resolver (staff) account."""
        form = request.form
        if request.method == "POST":
            errors = []
            name = clean_text(form, "name", "Name", 2, 80, errors)
            email = clean_text(form, "email", "Email", 5, 254, errors).lower()
            password = form.get("password") or ""
            role = form.get("role")
            if "@" not in email:
                errors.append("Please enter a valid email address.")
            if role not in ("reporter", "resolver"):
                errors.append("Role must be reporter or resolver.")
            if not 8 <= len(password) <= 200:
                errors.append("Password must be at least 8 characters.")
            if not errors and query("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
                errors.append("An account with that email already exists.")
            if errors:
                for e in errors:
                    flash(e, "error")
            else:
                execute("INSERT INTO users (email, name, password_hash, role) VALUES (?, ?, ?, ?)",
                        (email, name, generate_password_hash(password), role))
                flash(f"Created {role} account for {email}.", "ok")
                return redirect(url_for("admin_users"))
        users = query("""SELECT u.id, u.name, u.email, u.role, u.is_admin, u.created_at,
                                (SELECT COUNT(*) FROM reports r WHERE r.reporter_id = u.id) AS reported,
                                (SELECT COUNT(*) FROM reports r WHERE r.assignee_id = u.id
                                   AND r.status != 'Resolved') AS assigned
                         FROM users u ORDER BY u.role DESC, u.name""")
        return render_template("admin_users.html", users=users, form=form)
