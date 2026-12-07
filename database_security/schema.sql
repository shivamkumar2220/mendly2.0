-- Mendly database schema (SQLite).
-- database_security/setup_db.py runs this file, then adds the demo data.

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS activity;
DROP TABLE IF EXISTS metoo;
DROP TABLE IF EXISTS comments;
DROP TABLE IF EXISTS reports;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS buildings;
DROP TABLE IF EXISTS login_attempts;
DROP TABLE IF EXISTS pending_signups;
DROP TABLE IF EXISTS users;

-- People who use the system. role decides what they may do.
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    name          TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,                -- werkzeug scrypt hash, never plain text
    role          TEXT    NOT NULL CHECK (role IN ('reporter', 'resolver')),
    is_admin      INTEGER NOT NULL DEFAULT 0,      -- admins may create resolver accounts
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Places on campus. A report points at a building, plus free-text room/spot.
CREATE TABLE buildings (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    code  TEXT NOT NULL UNIQUE,                    -- short code, e.g. 'AI'
    name  TEXT NOT NULL
);

-- The categories the ML model predicts, each owned by a maintenance team.
CREATE TABLE categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,              -- must match the labels in data/complaints.csv
    team        TEXT NOT NULL,                     -- team that handles this category
    description TEXT NOT NULL
);

-- The problem reports themselves.
CREATE TABLE reports (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id         INTEGER NOT NULL REFERENCES users(id),
    title               TEXT    NOT NULL,
    building_id         INTEGER NOT NULL REFERENCES buildings(id),
    room                TEXT    NOT NULL,          -- room number or spot inside the building
    description         TEXT    NOT NULL,
    -- answers to the impact questions
    people_affected     INTEGER NOT NULL CHECK (people_affected BETWEEN 1 AND 100000),
    severity            TEXT    NOT NULL CHECK (severity IN ('minor', 'moderate', 'severe')),
    disruption          TEXT    NOT NULL CHECK (disruption IN ('low', 'medium', 'high')),  -- academic impact
    duration_hours      REAL    NOT NULL CHECK (duration_hours BETWEEN 0 AND 8760),
    -- what the system worked out
    category_id         INTEGER NOT NULL REFERENCES categories(id),
    category_confidence REAL    NOT NULL,          -- model probability, 0-1
    urgency_score       INTEGER NOT NULL,
    urgency_level       TEXT    NOT NULL CHECK (urgency_level IN ('Critical', 'High', 'Medium', 'Low')),
    -- what staff decided (NULL = trust the system)
    urgency_override    TEXT    CHECK (urgency_override IN ('Critical', 'High', 'Medium', 'Low')),
    status              TEXT    NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'In Progress', 'Resolved')),
    assignee_id         INTEGER REFERENCES users(id),   -- resolver working on it
    created_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_reports_reporter ON reports(reporter_id);
CREATE INDEX idx_reports_status   ON reports(status);

-- Conversation on a report between the reporter and staff.
CREATE TABLE comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id  INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    body       TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- "This affects me too": one row per (report, user). Raises the urgency score.
CREATE TABLE metoo (
    report_id  INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (report_id, user_id)
);

-- Audit trail: who changed what, and when.
CREATE TABLE activity (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id  INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    field      TEXT    NOT NULL,                   -- 'created', 'status', 'urgency', 'assignee'
    old_value  TEXT,
    new_value  TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_activity_report ON activity(report_id);

-- Failed login counter used to slow down password guessing.
-- key is 'email:<address>' or 'ip:<address>'.
CREATE TABLE login_attempts (
    key          TEXT PRIMARY KEY,
    failures     INTEGER NOT NULL DEFAULT 0,
    last_failure REAL    NOT NULL                  -- unix timestamp
);

-- Sign-ups waiting for their emailed code (see email_otp.py). The real row in
-- users is created only after the code is entered. code_hash is an HMAC, never the code.
CREATE TABLE pending_signups (
    email         TEXT PRIMARY KEY COLLATE NOCASE,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    code_hash     TEXT NOT NULL,
    expires_at    REAL NOT NULL,                   -- unix timestamp
    attempts      INTEGER NOT NULL DEFAULT 0,      -- wrong codes so far
    sent_at       REAL NOT NULL                    -- last email, for the resend cooldown
);
