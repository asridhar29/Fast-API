import sqlite3
from app import hash_password
from db_create import DEFAULT_DATABASE, initialize_database

MESSAGES_NEEDED = 101

SAMPLE_USERS = [("quail", "acorn"), ("wren", "thistle"), ("finch", "poppy")]

ACTIVITIES = [
    "a study session", "coffee", "lunch", "pickup basketball", "a movie night",
    "a board game night", "a walk around campus", "a morning run", "trivia night",
    "a yoga class", "the club meeting",
]

TIMES = [
    "tonight at 7", "tomorrow morning", "tomorrow at noon", "this Friday",
    "on Saturday afternoon", "on Sunday evening", "after class today",
    "early next week", "on Monday at 4", "this weekend",
]


def make_sample_messages():
    messages = [
        "Anyone going to tea at the Ath?",
        "See you there!",
        "Meet by the Social Stairs at **three**.",
        "Messages can use *italic*, **bold** and `code`.",
    ]
    for activity in ACTIVITIES:
        for when in TIMES:
            if len(messages) % 2 == 0:
                messages.append("Anyone up for " + activity + " " + when + "?")
            else:
                messages.append("Reminder: " + activity + " is " + when + ". Bring a friend!")
    return messages


def add_sample_data(database_path):
    initialize_database(database_path)
    db = sqlite3.connect(database_path)

    user_ids = []
    for username, password in SAMPLE_USERS:
        user = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if user is None:
            cursor = db.execute("INSERT INTO users (username, password) VALUES (?, ?)",
                                (username, hash_password(password)))
            user_ids.append(cursor.lastrowid)
        else:
            user_ids.append(user[0])

    count = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    missing = MESSAGES_NEEDED - count
    sample_messages = make_sample_messages()
    newest_id = None
    for number in range(max(missing, 0)):
        sender_id = user_ids[number % len(user_ids)]
        hours_later = "+" + str(number) + " hours"
        cursor = db.execute(
            "INSERT INTO messages (sender_id, message, created_at) "
            "VALUES (?, ?, datetime('2026-11-01 08:00:00', ?))",
            (sender_id, sample_messages[number], hours_later))
        newest_id = cursor.lastrowid

    reply_count = db.execute("SELECT COUNT(*) FROM replies").fetchone()[0]
    if newest_id is not None and reply_count == 0:
        db.execute("INSERT INTO replies (message_id, sender_id, reply) VALUES (?, ?, ?)",
                   (newest_id, user_ids[0], "Count me in!"))
        db.execute("INSERT INTO replies (message_id, sender_id, reply) VALUES (?, ?, ?)",
                   (newest_id, user_ids[1], "I can bring snacks."))

    db.commit()
    db.close()
    if missing > 0:
        print("Added", missing, "sample messages.")
    else:
        print("The database already has", count, "messages. Nothing added.")


if __name__ == "__main__":
    add_sample_data(DEFAULT_DATABASE)
