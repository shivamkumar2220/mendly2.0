# database_security/

| File | What it does |
|---|---|
| `schema.sql` | The 9 tables, foreign keys, CHECK constraints, indexes |
| `setup_db.py` | Creates (resets!) the database with demo users, buildings and reports: `python database_security/setup_db.py` |
| `auth.py` | Session user, CSRF, security headers, role decorators, login throttling, login/register/verify-email/logout/admin pages |
| `email_otp.py` | Sign-up email verification: 6-digit code (stored as an HMAC hash, expires in 10 min, 5 tries, 60 s resend cooldown), sent by SMTP |
| `validation.py` | Server-side checks of every form field |
| `manage.py` | CLI to create accounts: `python database_security/manage.py create-user --email ... --name ... --role resolver` |
