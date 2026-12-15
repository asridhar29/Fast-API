import os
import sqlite3

FOLDER = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATABASE = os.path.join(FOLDER, "social.db")


def initialize_database(database_path=DEFAULT_DATABASE):
    # schema.sql only creates missing tables, so existing data is kept.
    with open(os.path.join(FOLDER, "schema.sql")) as schema_file:
        schema = schema_file.read()
    connection = sqlite3.connect(database_path)
    connection.executescript(schema)

    # An older messages table has no edited_at column, so add it.
    columns = connection.execute("PRAGMA table_info(messages)").fetchall()
    names = [column[1] for column in columns]
    if "edited_at" not in names:
        connection.execute("ALTER TABLE messages ADD COLUMN edited_at TIMESTAMP")
        connection.commit()
    connection.close()


if __name__ == "__main__":
    initialize_database()
    print("Database ready:", DEFAULT_DATABASE)
