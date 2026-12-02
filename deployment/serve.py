"""
Production server (Member 6: Integration & Deployment).

`python start.py` uses Flask's development server, which is fine on a laptop.
For a real deployment, use waitress (a production WSGI server that also runs on Windows):

    pip install waitress
    python deployment/serve.py

Set SECRET_KEY in the environment, and COOKIE_SECURE=1 when served over HTTPS.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import config  # noqa: E402

if not Path(config.DATABASE_PATH).exists():          # first start: create DB + demo data
    subprocess.check_call([sys.executable, str(ROOT / "database_security" / "setup_db.py")])

from waitress import serve  # noqa: E402

from ai_search import embeddings  # noqa: E402
from backend.app import app  # noqa: E402

embeddings.warm_up()
port = int(os.environ.get("PORT", "8000"))
print(f"Serving Mendly on http://0.0.0.0:{port}")
serve(app, host="0.0.0.0", port=port)
