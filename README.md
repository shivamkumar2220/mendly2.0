# Mendly
**Spot it. Report it. Mended.**

Mendly is a campus problem-reporting app. Students report problems such as broken Wi-Fi, a dead projector, a leaking tap or a faulty microscope. The system **sorts each report into a category with a small ML model** and **scores its urgency with simple rules**. The maintenance team then works through one list, most urgent first.

Stack: **Flask** (Python) · **SQLite** · **scikit-learn** · **sentence-transformers + FAISS** · optional **Gemini** · server-rendered HTML + a little vanilla JS. No build step.

---

## Quick start (one command)

```bash
pip install -r requirements-ai.txt   # full: + MiniLM semantic search (or requirements.txt for the light core)
python start.py
```

`start.py` does the following on first run:
1. Creates `.env` from `.env.example` with a random `SECRET_KEY`.
2. Trains the category model (`ml/train.py`).
3. Creates the database with demo data (`database_security/setup_db.py`).
4. Starts the server at **http://127.0.0.1:5000**.

### Demo accounts
All accounts use the password `mendly-demo-123` (set by `DEMO_PASSWORD` in `.env`).

| Email | Role |
|---|---|
| `aisha@campus.edu`, `tom@campus.edu`, `lena@campus.edu` | reporter (student) |
| `ravi@campus.edu`, `mei@campus.edu` | resolver (staff) |
| `admin@campus.edu` | resolver + admin (can create staff accounts) |

To reset the demo data, run `python database_security/setup_db.py`. This wipes the database.

To run the end-to-end test: `python deployment/test_e2e.py`.

---

## Features
| | Reporter (student) | Resolver (staff) |
|---|---|---|
| Submit a report (title, building + room, description, 4 impact questions) | ✓ | |
| See the auto category + urgency (with score) right after submitting | ✓ | |
| Dashboard: KPIs, charts by urgency/category, search + filters | own reports only | all reports |
| Change status / override urgency / assign, saved instantly with a toast | | ✓ |
| Comment thread on a report | own reports | any report |
| Live duplicate check while typing + "This affects me too" (raises urgency) | ✓ | |
| Quick-fix assistant: semantic search over campus troubleshooting guides | ✓ | ✓ |
| "Ask Mendly" chatbot (`/staff/chat`): ask about live reports, past fixes and guides | | ✓ |
| "Possibly the same incident" panel on each report | | ✓ |
| Activity log (who changed what) | ✓ | ✓ |
| Create staff accounts (`/admin/users` or `manage.py`) | | admin only |

---

## How the AI works (`ml/` + `ai_search/`)
The AI part is adapted from the **CampusFix** project: its dataset, priority engine, incident detection and knowledge base. Gemini is **optional**: with `GEMINI_API_KEY` set, it writes the quick-fix answers from the retrieved guides (full RAG). Without a key, everything still works and the guides' own steps are shown.

| Module | Adapted from | What it does |
|---|---|---|
| `ml/classifier.py` | `main.py`, `/predict` | TF-IDF + logistic regression → category |
| `ml/priority.py` | `priority_engine.py` | impact answers → points → urgency level |
| `ai_search/incidents.py` | `incident_detection.py` | same building + MiniLM similarity → duplicate reports |
| `ai_search/assistant.py` | `rag_service.py` | MiniLM + FAISS search over `knowledge_base/` → matching guides (TF-IDF + synonyms when MiniLM isn't installed) |
| `ai_search/gemini.py` | `rag_service.py` | Optional: Gemini writes the answer from those guides only (REST call, no extra package) |
| `ai_search/embeddings.py` | `similarity_service.py` | loads `all-MiniLM-L6-v2` once; falls back to TF-IDF if it isn't installed |

### 1. Category: ML classifier
- **Data:** `ml/data/campusfix_complaints.csv` (200 complaints from CampusFix) + `ml/data/complaints.csv` (313 written for Mendly). Labels: **IT, Classroom, Maintenance, Lab Equipment**.
- **Model:** word 1-2-gram + character 3-5-gram TF-IDF → logistic regression. The character features cope with typos.
- **Check quality:** `python ml/evaluate.py` prints held-out accuracy, a per-category precision/recall/F1 report, a confusion matrix, the misclassified sentences, and 5-fold cross-validation. It also compares against the original CampusFix pipeline:

  | Pipeline (same 513 examples) | 5-fold CV accuracy |
  |---|---|
  | CampusFix: word TF-IDF + LR | 86.4% |
  | Mendly: word + char TF-IDF + LR | **89.5%** |

### 2. Urgency: CampusFix priority engine (`ml/priority.py`)
| Factor | Points |
|---|---|
| Students affected | 1-9 → 1 · 10-49 → 2 · 50-99 → 3 · 100+ → 4 |
| Severity | minor 1 · moderate 2 · severe 3 |
| Academic impact (disruption) | low 1 · medium 2 · high 3 |
| Duration | under 8 h → 1 · 8-23 h → 2 · 24 h+ → 3 |
| "Affects me too" (Mendly extra) | +1 each, max +3 |

| Total | Level |
|---|---|
| 11+ | **Critical** |
| 8-10 | **High** |
| 5-7 | **Medium** |
| below 5 | **Low** |

The form offers friendly duration choices ("Most of today", "1-3 days"…), each stored as a number of hours. The score and the level are both stored. Staff overrides go in a separate column, so the system's original level is never lost.

### 3. Incident detection: "is this already reported?"
While a student types a report, the form sends the text to `/api/similar`. The server compares it with open reports **in the same building** using MiniLM sentence embeddings (cosine similarity):
- **≥ 0.50** is "likely the same incident" (the CampusFix threshold).
- **≥ 0.35** is "similar" (added because short complaints about the same fault often score 0.3-0.5).

The student can tap **Affects me too** instead of filing a duplicate. Staff see a **Possibly the same incident** panel on every report.

### 4. Quick-fix assistant (`/assistant`)
Students describe a problem in their own words. The question is embedded with MiniLM, searched against the chunked `ai_search/knowledge_base/*.txt` guides with a FAISS inner-product index, and any guide scoring ≥ 0.32 is shown: its steps, causes, safety note and escalation advice. If `GEMINI_API_KEY` is set, Gemini (`gemini-3.5-flash-lite`, same as CampusFix) also writes a short answer using **only** those guides. It's never called for off-topic questions, it's limited to 10 calls a minute, and any error falls back to the guide's steps. The best-matching guide is also shown right after a report is submitted ("While you wait").

To add a guide, drop a `.txt` file in `ai_search/knowledge_base/` in the same format (`Document:`, `Category:`, `Problem:`, `Possible Causes:`, `Troubleshooting Steps:`, `Escalation:`, `Important:`) and restart the app.

### 5. "Ask Mendly" staff chatbot (`/staff/chat`)
A chat for staff only, built on the same retrieval. For every message, `ai_search/staff_chat.py` finds the **unresolved reports**, **past fixes** (staff comments on resolved reports) and **guides** that match it, and always adds a small live overview: counts by status and urgency, the 5 most urgent unresolved reports, and what's assigned to the person asking. Gemini answers from **only** that, with the last 3 questions and answers so follow-ups like "who is working on it?" work. Report numbers in the answer (`#12`) link to the report, and each answer lists the sources it was built from. Without a Gemini key, the chat still shows the matching sources.

Privacy: Gemini gets report titles, descriptions, locations, status and staff names, but never reporter names, emails or passwords (checked in `deployment/test_e2e.py`). Report text is treated as data, not instructions.

**Install options:** `requirements.txt` is the light core (fine for Vercel). `pip install -r requirements-ai.txt` adds MiniLM + FAISS for semantic search; the model (~90 MB) downloads once on first run. Without them, search uses TF-IDF with a synonym list (wifi = Wi-Fi = internet…), which answered 20/20 test questions correctly and rejected 6/6 off-topic ones.

---

## Database (`database_security/schema.sql`)

```
users ──< reports >── buildings          reports ──< comments
              │                           reports ──< metoo  (one per user, raises score)
              ├── categories (+ team)     reports ──< activity (audit log)
              └── assignee → users        login_attempts (throttling)
```

| Table | Purpose |
|---|---|
| `users` | email, name, scrypt password hash, role (`reporter`/`resolver`), `is_admin` |
| `buildings` | campus buildings (code + name); a report points at one, plus a free-text room |
| `categories` | the 4 model labels plus the team that owns each |
| `reports` | the report, the impact answers, predicted category + confidence, score, level, override, status, assignee |
| `comments` | conversation between the reporter and staff |
| `metoo` | "this affects me too" votes (primary key = report + user, so one per person) |
| `activity` | every create/status/urgency/assignee change, with old → new values |
| `login_attempts` | failed-login counters per email and per IP |

`CHECK` constraints in the schema repeat the allowed values as a second safety net behind the server-side validation.

---

## Security
- **Passwords** are hashed with Werkzeug's scrypt and are never stored in plain text.
- **Login throttling:** after 3 failures for an email *or* IP, each further attempt must wait 5 s, 10 s, 20 s… up to 15 min (HTTP 429). The response time is the same for unknown emails, so attackers can't use it to find accounts.
- **Session:** Flask's signed cookie with `HttpOnly`, `SameSite=Lax` and an 8-hour lifetime; `Secure` too when `COOKIE_SECURE=1`. The session is cleared on login.
- **Roles are checked on the server** for every route (`login_required`, `role_required`, `admin_required` in `database_security/auth.py`). A reporter who requests someone else's report gets a 404, and a reporter calling the staff API gets a 403.
- **CSRF:** every POST (forms and `fetch`) must carry a per-session token.
- **SQL injection:** every query uses `?` parameters. Filters are built from fixed SQL fragments plus parameter values.
- **XSS:** Jinja auto-escapes all output. JS writes user text with `textContent` only. A strict **Content-Security-Policy** (`script-src 'self'`, no inline scripts or styles) is a second line of defence.
- **Validation:** lengths, allowed values and number ranges are checked on the server (`database_security/validation.py`) and again by DB `CHECK` constraints. Request bodies are capped at 64 KB.
- **Secrets** live in `.env` (git-ignored); `.env.example` documents them.

### Privacy note on "affects me too"
Reporters can't see each other's reports. The one deliberate exception is the "Already reported here?" panel on the new-report form. It shows only the **title, room, category, similarity and vote count** of open reports in the chosen building, never the reporter's name or the description. This lets students upvote instead of filing duplicates.

---

## Admin tasks
```bash
# create a staff account (the password is prompted for, not typed on the command line)
python database_security/manage.py create-user --email sam@campus.edu --name "Sam Lee" --role resolver
python database_security/manage.py create-user --email boss@campus.edu --name "Boss" --role resolver --admin
```
Admins can also create accounts in the web UI under **Accounts**. Self sign-up always creates a reporter, and only after the email is verified: Mendly emails a 6-digit code and creates the account when it is entered.

**Email setup (for verification codes):** put your SMTP details in `.env`. For Gmail, turn on 2-Step Verification, create an App Password at https://myaccount.google.com/apppasswords, then set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=<your Gmail>` and `SMTP_PASSWORD=<the App Password>`. If these are empty, the code is printed in the server console instead.

Social login (Google/GitHub) is not implemented. It's optional in the brief. If it's added, new social users should be inserted with `role='reporter'`, exactly like `/register` does.

---

## Project layout
```
start.py              one-command startup
requirements.txt, .env.example, .gitignore, .dockerignore
backend/              app.py routes + API, db.py, config.py
frontend/             templates/, static/ (css, js, logo)
database_security/    schema.sql, setup_db.py, auth.py,
                      validation.py, manage.py
ml/                   classifier, train, evaluate, priority, data/
ai_search/            embeddings, incidents, assistant,
                      knowledge_base/
deployment/           test_e2e.py, serve.py, Dockerfile
instance/             the SQLite database (created at startup, git-ignored)
```
Each folder has its own README listing its files.
