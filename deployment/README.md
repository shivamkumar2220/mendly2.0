# deployment/ (Member 6: Integration & Deployment)

Also owns the root files: `start.py`, `requirements.txt`, `.env.example`, `.gitignore`, `.dockerignore`, `README.md`.

| File | What it does |
|---|---|
| `test_e2e.py` | End-to-end test of every member's part on a throwaway database: `python deployment/test_e2e.py` |
| `serve.py` | Production server (waitress): `pip install waitress` then `python deployment/serve.py` |
| `Dockerfile` | Container image; build from the project folder: `docker build -f deployment/Dockerfile -t mendly .` |

Before deploying: set a fresh `SECRET_KEY` as a host secret, serve over HTTPS with `COOKIE_SECURE=1`, and keep `instance/` on a persistent disk.
