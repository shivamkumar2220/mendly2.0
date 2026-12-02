# Mendly kaise kaam karta hai (Hinglish guide)

**Ek line mein:** Student campus ki problem report karta hai. AI khud category aur urgency decide karta hai. Staff ek list mein sab dekhta hai (sabse urgent sabse upar) aur kaam ka status update karta hai.

**Stack:** Flask (Python) + SQLite + scikit-learn + sentence-transformers/FAISS + Gemini (optional) + HTML/CSS/JS.

---

## Poora flow ek nazar mein

```
Student login  ->  Report form bharta hai  ->  Type karte waqt duplicate check
      |
      v
Submit  ->  ML model category batata hai  ->  Rules urgency score banate hain
      |
      v
Database mein save  ->  Student ko category + urgency + quick-fix guide dikhti hai
      |
      v
Staff dashboard (sabse urgent upar)  ->  Status / urgency / assignee update
```

---

## Step 1: Login (`database_security/auth.py`)

- User email + password se login karta hai.
- Password database mein seedha save nahi hota, uska **hash** save hota hai (scrypt). Isse koi database dekh bhi le to password pata nahi chalta.
- 3 baar galat password daala to wait karna padta hai (5 sec, 10 sec, 20 sec... max 15 min). Isse password guess karna mushkil ho jata hai.
- Login ke baad ek **signed, HttpOnly cookie** milti hai. Isi se server pehchanta hai ki aap kaun ho.

## Step 2: Do tarah ke users

| Role | Kya kar sakta hai |
|---|---|
| **Reporter (student)** | Sirf apni reports dekh aur bana sakta hai |
| **Resolver (staff)** | Saari reports dekh sakta hai, status/urgency/assignee badal sakta hai |
| **Admin (staff)** | Naye staff accounts bana sakta hai |

Ye check **server par har request pe** hota hai, sirf button chhupane se nahi.

## Step 3: Student report bharta hai (`frontend/templates/new_report.html`)

Form mein: title, building + room, description, aur 4 sawaal:

1. Kitne log affected hain?
2. Problem kitni serious hai? (minor / moderate / severe)
3. Padhai pe kitna asar hai? (low / medium / high)
4. Kab se chal rahi hai?

## Step 4: Type karte waqt duplicate check (`ai_search/incidents.py`)

- Jaise hi student type karta hai, system usi building ki open reports se **matlab (meaning)** compare karta hai, MiniLM embeddings se.
- "Wi-Fi nahi chal raha" aur "internet baar baar disconnect" mein shabd alag hain, par matlab same hai, isliye system pakad leta hai.
- Similarity **50%+ = "likely same"**, **35%+ = "similar"**.
- Student naya report bharne ki jagah **"Affects me too"** daba sakta hai. Isse us report ki urgency badhti hai.

## Step 5: Submit hote hi AI kaam karta hai

### a) Category: ML model (`ml/classifier.py`)

- Title + description padh ke model batata hai: **IT, Classroom, Maintenance ya Lab Equipment**.
- 513 example complaints pe train hua hai (200 CampusFix ke + 313 naye).
- **TF-IDF:** text ko numbers mein badalta hai (kaunse shabd kitne important hain).
- **Logistic Regression:** un numbers se category guess karta hai, aur confidence bhi deta hai.
- Accuracy about **89.5%** hai. Check karne ke liye `python ml/evaluate.py` chalao.

### b) Urgency: rules se points (`ml/priority.py`, CampusFix ka engine)

| Sawaal | Points |
|---|---|
| Log affected | 1-9 = 1, 10-49 = 2, 50-99 = 3, 100+ = 4 |
| Seriousness | minor 1, moderate 2, severe 3 |
| Padhai pe asar | low 1, medium 2, high 3 |
| Kitne ghante se | 8 se kam = 1, 8-24 = 2, 24+ = 3 |
| "Affects me too" | har ek pe +1 (max +3) |

| Total score | Level |
|---|---|
| 11 ya zyada | **Critical** |
| 8 se 10 | **High** |
| 5 se 7 | **Medium** |
| 5 se kam | **Low** |

Score aur level dono save hote hain, aur report page pe har point ka hisaab dikhta hai.

### c) Turant help (`ai_search/assistant.py`)

Report ke saath matching troubleshooting guide dikhti hai ("While you wait"). Jaise Wi-Fi ke liye: "network forget karke dobara connect karo".

## Step 6: Data save hota hai (`database_security/schema.sql`)

SQLite database mein 8 tables:

| Table | Kya rakhta hai |
|---|---|
| `users` | Naam, email, password hash, role |
| `buildings` | Campus buildings |
| `categories` | 4 categories + kaunsi team sambhalti hai |
| `reports` | Har report, uske jawab, category, score, level, status |
| `comments` | Student aur staff ki baatcheet |
| `metoo` | "Affects me too" votes |
| `activity` | Kisne kya kab badla (audit log) |
| `login_attempts` | Galat login count (throttling ke liye) |

## Step 7: Staff dashboard (`backend/app.py` + `frontend/`)

- Saari reports ek table mein: **pehle urgency ke hisaab se, phir nayi wali upar**.
- Har urgency ka apna colour: Critical laal, High orange, Medium neela, Low hara.
- Staff dropdown se **status** (Open, In Progress, Resolved), **urgency** aur **assignee** badalta hai. Ye turant save hota hai aur chhota confirmation aata hai.
- Har report pe "Possibly the same incident" panel milta hai, jisme milti-julti reports dikhti hain.
- Upar KPI tiles (kitni open, kitni critical) aur charts (category-wise, urgency-wise) hain.
- Search aur filters (urgency, status, category, building) bhi hain.

## Step 8: Quick fixes page (`/assistant`)

- Student apne shabdon mein problem likhta hai, system sahi guide dhoondh ke steps dikhata hai.
- Guides `ai_search/knowledge_base/` folder mein `.txt` files hain. Nayi guide daalni ho to bas nayi file daalo.
- **Ye RAG hai:** pehle sahi guide dhoondhi jaati hai (Retrieval), phir **Gemini** sirf usi guide se chhota, aasaan jawab likhta hai (Generation).
- Gemini ko sirf guide aur sawaal bheja jaata hai. Use bola gaya hai ki apni taraf se kuch na banaye.
- `GEMINI_API_KEY` na ho, ya Gemini fail ho jaye, to guide ke steps seedha dikh jaate hain. Page kabhi band nahi hota.
- Off-topic sawaal (jaise "canteen ka khana thanda hai") pe Gemini call hi nahi hota.

---

## Security ek nazar mein

| Khatra | Bachav |
|---|---|
| Password chori | Hash karke save (scrypt) |
| Password guessing | Login throttling (wait time badhta jata hai) |
| SQL injection | Har query mein `?` parameters |
| XSS (`<script>` daalna) | Jinja auto-escape + Content-Security-Policy |
| Fake form submit (CSRF) | Har POST ke saath secret token |
| Student doosre ki report dekhe | Server pe role check (404 error) |
| Galat input | Server pe validation + database CHECK constraints |

---

## Chalana kaise hai

```
pip install -r requirements.txt
python start.py
```

Phir browser mein kholo: **http://127.0.0.1:5000**

| Login | Email | Password |
|---|---|---|
| Student | `aisha@campus.edu` | `mendly-demo-123` |
| Staff | `ravi@campus.edu` | `mendly-demo-123` |
| Admin | `admin@campus.edu` | `mendly-demo-123` |

**Kaam ke commands:**

| Command | Kya karta hai |
|---|---|
| `python ml/evaluate.py` | Model ki accuracy report |
| `python ml/train.py` | Model dobara train karna |
| `python database_security/setup_db.py` | Database reset (saara data mit jayega) |
| `python deployment/test_e2e.py` | Poore app ka test (21 checks) |

---

## Kaun kya sambhalta hai

| Folder | Member | Kaam |
|---|---|---|
| `backend/` | 1 | Routes, dashboard, API |
| `frontend/` | 2 | Design, pages, JavaScript |
| `database_security/` | 3 | Tables, login, security, validation |
| `ml/` | 4 | Category model + urgency scoring |
| `ai_search/` | 5 | Duplicate check + quick fixes |
| `deployment/` | 6 | Testing, server, Docker, GitHub |

---

## Presentation ke common sawaal

**Q: Flask kyun, FastAPI kyun nahi?**
Hamara app apne pages aur login sessions khud serve karta hai. Flask mein templates aur sessions built-in hain, isliye kam code aur ek hi server chahiye.

**Q: Category ke liye bada AI model kyun nahi?**
Chhota TF-IDF model fast hai, offline chalta hai, aur 89.5% accurate hai. Ek student project ke liye ye kaafi hai aur samjhana bhi aasan hai.

**Q: Urgency ML se kyun nahi, rules se kyun?**
Rules se har koi dekh sakta hai ki score kaise bana. Staff ko bharosa hota hai, aur zarurat ho to staff override bhi kar sakta hai.

**Q: RAG kaise use hua hai?**
Retrieval: MiniLM + FAISS (ya TF-IDF) se sahi guide milti hai. Generation: Gemini usi guide se jawab likhta hai. Gemini ko sirf guide di jaati hai, isliye wo galat baat kam banata hai, aur key na ho to app phir bhi chalta hai.

**Q: Gemini free hai?**
Haan, Google AI Studio ka free tier hai (limits ke saath). Humne 10 calls/minute ki limit bhi lagayi hai taaki free quota bache.
