# database_security/ (Member 3: Database & Security)

| File | What it does |
|---|---|
| `schema.sql` | The 8 tables, foreign keys, CHECK constraints, indexes |
| `setup_db.py` | Creates (resets!) the database with demo users, buildings and reports: `python database_security/setup_db.py` |
| `auth.py` | Session user, CSRF, security headers, role decorators, login throttling, login/register/logout/admin pages |
| `validation.py` | Server-side checks of every form field |
| `manage.py` | CLI to create accounts: `python database_security/manage.py create-user --email ... --name ... --role resolver` |
