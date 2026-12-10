from pathlib import Path
import sqlite3


def initialize_database(database_path="social.db"):
    """Create a missing database at this path; preserve an existing one."""
    database = Path(database_path)
    if database.exists():
        return
    schema_file = Path(__file__).with_name("schema.sql")
    schema = schema_file.read_text(encoding="utf-8")

    connection = sqlite3.connect(database)
    connection.executescript(schema)
    connection.close()


if __name__ == "__main__":
    initialize_database()
