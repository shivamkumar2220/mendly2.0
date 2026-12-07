# backend/

| File | What it does |
|---|---|
| `app.py` | Creates and configures the Flask app (cookies, CSRF/auth hooks, error pages), then loads the route files |
| `routes_reports.py` | Dashboard, report form, report page, comments |
| `routes_api.py` | JSON API for `app.js`: staff status/urgency/assignee updates, duplicate check, "affects me too" |
| `routes_ai.py` | Staff Solutions page (`/assistant`) and the "Ask Mendly" chatbot (`/staff/chat`, `/api/staff/chat`) |
| `queries.py` | Shared report SQL: dashboard search + filters, chart numbers, unresolved / resolved-with-fixes lists, permission-checked report loading |
| `db.py` | SQLite connection and parameterised `query()` / `execute()` helpers |
| `config.py` | Settings read from `.env` / environment variables |

Plugs in: `database_security.auth` (role checks), `database_security.validation`, `ml.classifier`, `ml.priority`, `ai_search.incidents`, `ai_search.assistant`, `ai_search.past_fixes`, `ai_search.staff_chat`.
