"""
Settings, read from environment variables (or a local .env file).
Secrets never live in the code. Copy .env.example to .env and edit it.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # the project folder


def _load_dotenv(path: Path) -> None:
    """Tiny .env reader (KEY=value lines). Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")

SECRET_KEY = os.environ.get("SECRET_KEY", "")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "instance/mendly.db")
if not os.path.isabs(DATABASE_PATH):            # relative paths are relative to the project folder
    DATABASE_PATH = str(ROOT / DATABASE_PATH)
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5000"))
# Set to 1 when served over HTTPS so the session cookie is only sent over TLS.
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
# Optional: Gemini writes the quick-fix answers (free key at https://aistudio.google.com).
# Empty = the assistant shows the matching guide's steps instead.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")   # same model as CampusFix
# Password for the demo accounts created by setup_db.py
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "mendly-demo-123")
# Email for sign-up verification codes (SMTP). With Gmail: SMTP_HOST=smtp.gmail.com,
# SMTP_PORT=587, SMTP_USER=your Gmail, SMTP_PASSWORD=a 16-character App Password.
# Empty = codes are printed in the server console (fine for local testing).
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "").replace(" ", "")
MAIL_FROM = os.environ.get("MAIL_FROM", "").strip()       # defaults to SMTP_USER
