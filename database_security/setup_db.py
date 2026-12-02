"""
Create (or reset!) the database and fill it with demo data.

    python database_security/setup_db.py

Demo accounts (password from DEMO_PASSWORD in .env, default 'mendly-demo-123'):
    admin@campus.edu    resolver + admin
    ravi@campus.edu     resolver
    mei@campus.edu      resolver
    aisha@campus.edu    reporter
    tom@campus.edu      reporter
    lena@campus.edu     reporter
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # project folder

import os
import random
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from backend import config, db  # noqa: E402
from ml import priority  # noqa: E402
from ml.classifier import predict_category  # noqa: E402

USERS = [
    # email, name, role, is_admin
    ("admin@campus.edu", "Facilities Admin", "resolver", 1),
    ("ravi@campus.edu", "Ravi Menon", "resolver", 0),
    ("mei@campus.edu", "Mei Chen", "resolver", 0),
    ("aisha@campus.edu", "Aisha Khan", "reporter", 0),
    ("tom@campus.edu", "Tom Okafor", "reporter", 0),
    ("lena@campus.edu", "Lena Fischer", "reporter", 0),
]

BUILDINGS = [
    ("LIB", "Central Library"),
    ("SCI", "Science Block"),
    ("ENG", "Engineering Building"),
    ("LEC", "Lecture Complex"),
    ("ADM", "Administration Building"),
    ("HOS-A", "Hostel A"),
    ("HOS-B", "Hostel B"),
    ("CAF", "Cafeteria"),
    ("SPT", "Sports Centre"),
]

CATEGORIES = [
    ("IT", "IT Services", "Wi-Fi, network, accounts, computers, printers and software"),
    ("Classroom", "Teaching Spaces", "Projectors, AV, boards, desks and seating in teaching rooms"),
    ("Maintenance", "Estates & Facilities", "Plumbing, electrics, heating, lifts, doors, cleaning, pests"),
    ("Lab Equipment", "Lab Technicians", "Scientific instruments and workshop machines"),
]

# title, building code, room, description, people, severity, academic impact, hours,
# reporter email, status, days ago
REPORTS = [
    ("Wi-Fi dropping every few minutes", "LIB", "2nd floor reading area",
     "The campus wifi disconnects every few minutes and I have to log in again. Many students around me have the same problem.",
     80, "moderate", "high", 48, "aisha@campus.edu", "In Progress", 2),
    ("Projector will not turn on", "LEC", "Room 204",
     "The ceiling projector shows no power light. Lecturer had to cancel the slides for our 9am class.",
     60, "moderate", "high", 3, "tom@campus.edu", "Open", 0),
    ("Leaking tap in washroom", "SCI", "Ground floor men's washroom",
     "The left tap keeps dripping even when fully closed. Water is pooling under the sink.",
     5, "minor", "low", 168, "lena@campus.edu", "Open", 6),
    ("Fume hood alarm going off", "SCI", "Chemistry Lab 3",
     "The fume hood alarm beeps constantly and the airflow indicator is red. We stopped our practical for safety.",
     25, "severe", "high", 3, "aisha@campus.edu", "Open", 0),
    ("Lift stuck between floors", "ADM", "Main lift",
     "The lift stopped between floors 2 and 3 with the doors shut. It is now out of service and the stairs are crowded.",
     150, "severe", "medium", 3, "tom@campus.edu", "In Progress", 1),
    ("No hot water in showers", "HOS-B", "Floor 3 bathrooms",
     "Showers on the third floor only give cold water in the morning and evening.",
     40, "moderate", "low", 168, "lena@campus.edu", "Resolved", 9),
    ("Oscilloscope shows no trace", "ENG", "Electronics Lab bench 6",
     "The oscilloscope powers on but no signal trace appears on any channel even with the probe calibration signal.",
     4, "moderate", "medium", 48, "tom@campus.edu", "Open", 3),
    ("Printer jobs stuck in queue", "LIB", "Print room",
     "The library printer is offline. My print jobs have been stuck in the queue for an hour.",
     30, "minor", "medium", 3, "aisha@campus.edu", "Resolved", 4),
    ("Broken chairs in classroom", "LEC", "Room 112",
     "Four chairs have broken backs and one desk collapsed when someone leaned on it.",
     12, "moderate", "low", 336, "lena@campus.edu", "Open", 12),
    ("Sparking power socket", "HOS-A", "Room A-214",
     "The power socket next to my desk sparks when I plug in my charger. There is a burning smell.",
     2, "severe", "medium", 3, "aisha@campus.edu", "Open", 0),
    ("Microphone cutting out", "LEC", "Hall B",
     "The lecture hall microphone cuts out every few seconds so students at the back cannot hear.",
     200, "minor", "medium", 48, "tom@campus.edu", "In Progress", 2),
    ("Cockroaches in kitchen", "CAF", "Back kitchen",
     "Saw several cockroaches near the food prep area and under the sinks.",
     300, "moderate", "low", 3, "lena@campus.edu", "Open", 1),
]

COMMENTS = [
    # report index (0-based in REPORTS), author email, text
    (0, "ravi@campus.edu", "Thanks for reporting. We have found a faulty access point and a replacement is on order."),
    (0, "aisha@campus.edu", "Thank you! It is still dropping today."),
    (4, "mei@campus.edu", "Lift engineer is on site. Please use the east stairs for now."),
    (5, "ravi@campus.edu", "Boiler thermostat replaced. Hot water should be back. Let us know if not."),
]

METOO = [
    # report index, user email
    (0, "tom@campus.edu"), (0, "lena@campus.edu"),
    (11, "aisha@campus.edu"),
]


def ts(days_ago: int, hour_jitter: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago, hours=hour_jitter)).strftime("%Y-%m-%d %H:%M:%S")


def main() -> None:
    if not os.environ.get("SECRET_KEY"):
        print("Note: SECRET_KEY is not set. Copy .env.example to .env before running the app.")
    os.makedirs(os.path.dirname(config.DATABASE_PATH), exist_ok=True)
    conn = db.connect()
    with open(os.path.join(config.ROOT, "database_security", "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())

    pw_hash = generate_password_hash(config.DEMO_PASSWORD)  # one hash, reused for speed
    user_ids = {}
    for email, name, role, is_admin in USERS:
        cur = conn.execute(
            "INSERT INTO users (email, name, password_hash, role, is_admin) VALUES (?, ?, ?, ?, ?)",
            (email, name, pw_hash, role, is_admin),
        )
        user_ids[email] = cur.lastrowid

    building_ids = {}
    for code, name in BUILDINGS:
        building_ids[code] = conn.execute(
            "INSERT INTO buildings (code, name) VALUES (?, ?)", (code, name)).lastrowid

    category_ids = {}
    for name, team, desc in CATEGORIES:
        category_ids[name] = conn.execute(
            "INSERT INTO categories (name, team, description) VALUES (?, ?, ?)", (name, team, desc)).lastrowid

    metoo_counts = {}
    for idx, _ in METOO:
        metoo_counts[idx] = metoo_counts.get(idx, 0) + 1

    random.seed(7)
    resolvers = [e for e, _, role, _ in USERS if role == "resolver"]
    report_ids = []
    for i, (title, bcode, room, desc, people, sev, dis, dur, reporter, status, days) in enumerate(REPORTS):
        # Demo reports go through the same ML + scoring as real ones
        category, confidence = predict_category(title, desc)
        result = priority.recommend_priority(people, sev, dis, dur, metoo_counts.get(i, 0))
        score, level = result["total_score"], result["recommended_priority"]
        created = ts(days, random.randint(0, 8))
        assignee = user_ids[random.choice(resolvers)] if status != "Open" else None
        cur = conn.execute(
            """INSERT INTO reports (reporter_id, title, building_id, room, description,
                   people_affected, severity, disruption, duration_hours, category_id, category_confidence,
                   urgency_score, urgency_level, status, assignee_id, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_ids[reporter], title, building_ids[bcode], room, desc, people, sev, dis, dur,
             category_ids[category], confidence, score, level, status,
             assignee, created, created),
        )
        report_ids.append(cur.lastrowid)
        conn.execute(
            "INSERT INTO activity (report_id, user_id, field, new_value, created_at) VALUES (?, ?, 'created', ?, ?)",
            (cur.lastrowid, user_ids[reporter], f"{category} / {level}", created),
        )

    for idx, email, body in COMMENTS:
        conn.execute("INSERT INTO comments (report_id, user_id, body) VALUES (?, ?, ?)",
                     (report_ids[idx], user_ids[email], body))
    for idx, email in METOO:
        conn.execute("INSERT INTO metoo (report_id, user_id) VALUES (?, ?)", (report_ids[idx], user_ids[email]))

    conn.commit()
    conn.close()
    print(f"Database ready at {config.DATABASE_PATH}")
    print(f"{len(USERS)} users, {len(BUILDINGS)} buildings, {len(CATEGORIES)} categories, {len(REPORTS)} reports")
    print(f"Demo password for every account: {config.DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
