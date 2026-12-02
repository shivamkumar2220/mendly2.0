"""
One-command start (Member 6: Integration & Deployment):   python start.py

1. creates .env from .env.example (with a fresh random SECRET_KEY) if missing
2. trains the ML model if it hasn't been trained yet
3. creates the database with demo data if it doesn't exist yet
4. starts the web server
"""
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def ensure_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        return
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.replace("SECRET_KEY=change-me", f"SECRET_KEY={secrets.token_hex(32)}")
    env.write_text(text, encoding="utf-8")
    print("Created .env with a random SECRET_KEY")


def main() -> None:
    try:
        import flask, sklearn  # noqa: F401
    except ImportError:
        print("Installing requirements…")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])

    ensure_env()
    from backend import config  # imported after .env exists so it picks the values up

    if not (ROOT / "ml" / "category_model.joblib").exists():
        subprocess.check_call([sys.executable, str(ROOT / "ml" / "train.py")])
    if not Path(config.DATABASE_PATH).exists():
        subprocess.check_call([sys.executable, str(ROOT / "database_security" / "setup_db.py")])

    from ai_search import embeddings
    from backend.app import app
    embeddings.warm_up()   # load the MiniLM model in the background
    print(f"\n  Mendly is running at http://{config.HOST}:{config.PORT}\n")
    app.run(host=config.HOST, port=config.PORT, debug=False)


if __name__ == "__main__":
    main()
