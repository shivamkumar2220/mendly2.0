"""
Email verification for sign-up: a 6-digit code sent by email.

Flow:
  1. /register checks the form and saves the sign-up in `pending_signups`
     (NOT in `users` yet), then emails a code.
  2. /verify-email takes the code. Only a correct, unexpired code creates the
     real account, so every account in `users` owns its email address.

Safety:
  * the code is stored as an HMAC hash, never in plain text
  * it expires after CODE_TTL seconds
  * after MAX_ATTEMPTS wrong tries the sign-up is thrown away
  * a new code can be sent only every RESEND_AFTER seconds

Email is sent with SMTP (e.g. Gmail + an App Password), configured in .env.
If SMTP is not configured (local development), the code is printed in the
server console instead.
"""
import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from backend import config, db

CODE_TTL = 10 * 60       # a code is valid for 10 minutes
MAX_ATTEMPTS = 5         # wrong codes allowed before the sign-up is discarded
RESEND_AFTER = 60        # seconds between two emails to the same address

TABLE_SQL = """
CREATE TABLE IF NOT EXISTS pending_signups (
    email         TEXT PRIMARY KEY COLLATE NOCASE,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    code_hash     TEXT NOT NULL,
    expires_at    REAL NOT NULL,
    attempts      INTEGER NOT NULL DEFAULT 0,
    sent_at       REAL NOT NULL
)"""


def ensure_table() -> None:
    """Create the table in databases made before this feature existed.
    A missing database is left alone: setup_db.py creates it with schema.sql."""
    if not os.path.exists(config.DATABASE_PATH):
        return
    conn = db.connect()
    try:
        conn.execute(TABLE_SQL)
        conn.commit()
    finally:
        conn.close()


def smtp_configured() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASSWORD)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(email: str, code: str) -> str:
    msg = f"{email.lower()}:{code}".encode()
    return hmac.new(config.SECRET_KEY.encode(), msg, hashlib.sha256).hexdigest()


def code_matches(email: str, code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_code(email, code), stored_hash)


def save_pending(email: str, name: str, password_hash: str, code: str) -> None:
    now = time.time()
    db.execute(
        """INSERT INTO pending_signups (email, name, password_hash, code_hash, expires_at, attempts, sent_at)
           VALUES (?, ?, ?, ?, ?, 0, ?)
           ON CONFLICT(email) DO UPDATE SET
             name = excluded.name, password_hash = excluded.password_hash,
             code_hash = excluded.code_hash, expires_at = excluded.expires_at,
             attempts = 0, sent_at = excluded.sent_at""",
        (email, name, password_hash, hash_code(email, code), now + CODE_TTL, now),
    )


def send_code(email: str, name: str, code: str) -> bool:
    """Email the code. Returns False if sending failed."""
    if not smtp_configured():
        print(f"[email] SMTP not configured. Verification code for {email}: {code}", flush=True)
        return True

    msg = EmailMessage()
    msg["Subject"] = f"Your Mendly verification code: {code}"
    msg["From"] = config.MAIL_FROM or config.SMTP_USER
    msg["To"] = email
    msg.set_content(
        f"Hi {name},\n\n"
        f"Your Mendly verification code is: {code}\n\n"
        f"It expires in {CODE_TTL // 60} minutes. If you did not sign up for Mendly, ignore this email.\n"
    )
    try:
        context = ssl.create_default_context()
        if config.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, context=context, timeout=15) as s:
                s.login(config.SMTP_USER, config.SMTP_PASSWORD)
                s.send_message(msg)
        else:
            with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as s:
                s.starttls(context=context)
                s.login(config.SMTP_USER, config.SMTP_PASSWORD)
                s.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        print(f"[email] Could not send verification code to {email}: {exc}", flush=True)
        return False
