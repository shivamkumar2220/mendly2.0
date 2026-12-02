"""
Database helpers (Member 1: Backend & API). Every query in the app uses "?" placeholders so user input is
always passed as a parameter and never pasted into SQL text (no SQL injection).
"""
import sqlite3

from flask import g

from backend import config


def connect(path: str = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row          # rows behave like dicts: row["title"]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """One connection per request, stored on Flask's request-scoped `g`."""
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql: str, params=(), one: bool = False):
    rows = get_db().execute(sql, params).fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql: str, params=()) -> int:
    """Run an INSERT/UPDATE/DELETE, commit, and return the new row id."""
    conn = get_db()
    cur = conn.execute(sql, params)
    conn.commit()
    return cur.lastrowid
