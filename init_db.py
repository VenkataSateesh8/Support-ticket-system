"""Create the database and tables. Add --seed for sample users."""
import sys
from pathlib import Path

import mysql.connector

from config import Config

SEED_USERS = [
    ("Admin", "admin@example.com", "admin"),
    ("Asha Agent", "asha@example.com", "agent"),
    ("Ravi Agent", "ravi@example.com", "agent"),
    ("Customer One", "customer@example.com", "customer"),
]


def init_db(db_name=Config.DB_NAME, seed=False):
    if not db_name.replace("_", "").isalnum():
        raise ValueError("DB_NAME may contain only letters, digits and _")
    conn = mysql.connector.connect(
        host=Config.DB_HOST, port=Config.DB_PORT,
        user=Config.DB_USER, password=Config.DB_PASSWORD,
    )
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4")
    cur.execute(f"USE `{db_name}`")
    schema = Path(__file__).with_name("schema.sql").read_text()
    for statement in filter(str.strip, schema.split(";")):
        cur.execute(statement)
    if seed:
        cur.executemany(
            "INSERT IGNORE INTO users (name, email, role, created_at) "
            "VALUES (%s, %s, %s, UTC_TIMESTAMP())",
            SEED_USERS,
        )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db(seed="--seed" in sys.argv)
    print(f"Database '{Config.DB_NAME}' is ready.")
