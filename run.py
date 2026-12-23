"""Start everything: database server, tables, sample users and the API."""
import threading
import webbrowser

import local_db
from app import create_app
from init_db import init_db

app = create_app()

if __name__ == "__main__":
    local_db.start()
    init_db(seed=True)   # safe to repeat: existing data is kept
    threading.Timer(1.5, webbrowser.open, ["http://127.0.0.1:5000"]).start()
    app.run(host="127.0.0.1", port=5000)
