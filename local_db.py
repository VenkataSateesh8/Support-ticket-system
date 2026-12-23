"""A private MySQL server for this project: no password, this computer only.

It uses the installed MySQL program with its own data folder and port, so the
existing MySQL service, its databases and its passwords are not touched.

    python local_db.py         start it
    python local_db.py stop    stop it
"""
import glob
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import mysql.connector

from config import Config

HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "support_desk_mysql"
DATA = HOME / "data"
READY = HOME / "initialized"   # written only after setup succeeds
LOG = HOME / "mysql.log"


def find_mysqld():
    found = os.getenv("MYSQLD") or shutil.which("mysqld")
    if found:
        return found
    matches = sorted(glob.glob(r"C:\Program Files\MySQL\MySQL Server *\bin\mysqld.exe"))
    if matches:
        return matches[-1]
    sys.exit("mysqld was not found. Set the MYSQLD variable to its full path.")


def connect():
    return mysql.connector.connect(
        host=Config.DB_HOST, port=Config.DB_PORT,
        user=Config.DB_USER, password=Config.DB_PASSWORD,
        connection_timeout=3,
    )


def is_running():
    try:
        connect().close()
        return True
    except mysql.connector.Error:
        return False


def base_command():
    # --no-defaults (must be first) ignores the settings of the installed service
    command = [find_mysqld(), "--no-defaults", f"--datadir={DATA}"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        command.append("--user=root")
    return command


def initialize():
    print("First run: creating the database folder (may take a minute)...")
    HOME.mkdir(parents=True, exist_ok=True)
    if DATA.exists():          # left over from an interrupted setup
        shutil.rmtree(DATA)
    result = subprocess.run(
        base_command() + ["--initialize-insecure", f"--log-error={LOG}"])
    if result.returncode != 0:
        sys.exit(f"MySQL setup failed. See {LOG}")
    READY.touch()


def start():
    if is_running():
        return
    if not READY.exists():
        initialize()
    command = base_command() + [
        f"--port={Config.DB_PORT}",
        "--bind-address=127.0.0.1",
        "--mysqlx=OFF",
        f"--log-error={LOG}",
    ]
    options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":        # keep running, without a window of its own
        options["creationflags"] = (subprocess.CREATE_NO_WINDOW
                                    | subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        command.append(f"--socket={HOME / 'mysql.sock'}")
        options["start_new_session"] = True

    print(f"Starting the project's MySQL on port {Config.DB_PORT}...")
    process = subprocess.Popen(command, **options)
    for _ in range(60):
        if is_running():
            return
        if process.poll() is not None:
            break
        time.sleep(1)
    sys.exit(f"MySQL did not start. See {LOG}")


def stop():
    if not is_running():
        print("It is not running.")
        return
    conn = connect()
    conn.cursor().execute("SHUTDOWN")
    conn.close()
    print("Stopped.")


if __name__ == "__main__":
    if "stop" in sys.argv:
        stop()
    else:
        start()
        print("Database server is running.")
