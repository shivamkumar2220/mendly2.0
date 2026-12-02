"""
Admin command line, for creating accounts without the web UI.

    python database_security/manage.py create-user --email sam@campus.edu --name "Sam Lee" --role resolver
    python database_security/manage.py create-user --email boss@campus.edu --name "Boss" --role resolver --admin

The password is asked for interactively, so it never ends up in shell history.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # project folder

import argparse
import getpass

from werkzeug.security import generate_password_hash

from backend import db  # noqa: E402


def create_user(args) -> None:
    password = getpass.getpass("Password (8+ chars): ")
    if len(password) < 8:
        raise SystemExit("Password too short.")
    conn = db.connect()
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (args.email.lower(),)).fetchone():
        raise SystemExit("A user with that email already exists.")
    conn.execute(
        "INSERT INTO users (email, name, password_hash, role, is_admin) VALUES (?, ?, ?, ?, ?)",
        (args.email.lower(), args.name, generate_password_hash(password), args.role, int(args.admin)),
    )
    conn.commit()
    print(f"Created {args.role}{' (admin)' if args.admin else ''}: {args.email}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mendly admin tools")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-user", help="create a reporter or resolver account")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--role", choices=["reporter", "resolver"], required=True)
    p.add_argument("--admin", action="store_true", help="also allow managing accounts")
    p.set_defaults(func=create_user)
    args = parser.parse_args()
    args.func(args)
