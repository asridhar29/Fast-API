"""Adds demo accounts and posts. Run with: python seed.py"""
from app import create_tables, get_db, hash_password

create_tables()
db = get_db()

if db.execute("SELECT id FROM users WHERE username = 'quail'").fetchone():
    print("Demo data is already there. Delete social.db to start over.")
else:
    demo_users = [("quail", "acorn"), ("wren", "thistle"), ("finch", "poppy")]
    for username, password in demo_users:
        db.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                   (username, hash_password(password)))

    demo_messages = [
        (2, "Anyone going to tea at the Ath?", "2026-11-23 12:10:00"),
        (1, "See you there!", "2026-11-23 12:25:00"),
        (2, "Meet by the Social Stairs at **three**.", "2026-11-23 13:05:00"),
    ]
    for sender_id, message, created_at in demo_messages:
        db.execute("INSERT INTO messages (sender_id, message, created_at) VALUES (?, ?, ?)",
                   (sender_id, message, created_at))

    # Extra posts so the home page has more than one page (50 per page).
    for number in range(1, 61):
        db.execute("INSERT INTO messages (sender_id, message, created_at) VALUES (?, ?, ?)",
                   (3, "Demo post number " + str(number), "2026-11-24 09:00:%02d" % number))

    db.commit()
    print("Added 3 demo users and 63 demo posts.")

db.close()
