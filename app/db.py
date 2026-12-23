from contextlib import contextmanager

import mysql.connector
from flask import current_app


@contextmanager
def transaction():
    """Yield a dict cursor. Commit on success, roll back on any error."""
    cfg = current_app.config
    conn = mysql.connector.connect(
        host=cfg["DB_HOST"], port=cfg["DB_PORT"], user=cfg["DB_USER"],
        password=cfg["DB_PASSWORD"], database=cfg["DB_NAME"],
    )
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
