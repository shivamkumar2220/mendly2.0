# backend/ (Member 1: Backend & API)

| File | What it does |
|---|---|
| `app.py` | Creates the Flask app; report form, dashboard, report page, comments, staff JSON API, duplicate-check API, quick-fix page |
| `db.py` | SQLite connection and parameterised `query()` / `execute()` helpers |
| `config.py` | Settings read from `.env` / environment variables |

Plugs in: `database_security.auth` (role checks), `database_security.validation`, `ml.classifier`, `ml.priority`, `ai_search.incidents`, `ai_search.assistant`.
