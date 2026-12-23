"""Settings for the project's private MySQL server (see local_db.py)."""


class Config:
    DB_HOST = "127.0.0.1"
    DB_PORT = 3307          # 3306 is left for the installed MySQL service
    DB_USER = "root"
    DB_PASSWORD = ""        # no password
    DB_NAME = "support_desk"

    # Hours allowed to resolve a ticket, by priority (SLA)
    SLA_HOURS = {"urgent": 4, "high": 8, "medium": 24, "low": 72}
