"""Add sample tickets through the REST API. Start run.py first."""
import json
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

API = "http://127.0.0.1:5000/api"


def call(method, path, body):
    request = Request(API + path, data=json.dumps(body).encode(), method=method,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=10) as response:
        return json.load(response)


# subject, category, priority, final status
SAMPLES = [
    ("Refund not received", "billing", "high", "resolved"),
    ("Cannot log in to my account", "account", "urgent", "in_progress"),
    ("App crashes on upload", "technical", "high", "assigned"),
    ("Change my email address", "account", "low", "closed"),
    ("Invoice shows wrong amount", "billing", "medium", "on_hold"),
    ("Question about plans", "general", "low", "open"),
]

try:
    for subject, category, priority, status in SAMPLES:
        ticket = call("POST", "/tickets", {
            "subject": subject, "description": subject + ". Please help.",
            "category": category, "priority": priority, "customer_id": 4})
        url = f"/tickets/{ticket['id']}"
        if status != "open":
            call("PATCH", url + "/assign", {"auto": True})
        if status in ("in_progress", "on_hold"):
            call("PATCH", url + "/status", {"status": status})
        if status in ("resolved", "closed"):
            call("PATCH", url + "/status",
                 {"status": "resolved", "resolution_notes": "Issue fixed"})
        if status == "closed":
            call("PATCH", url + "/status", {"status": "closed"})
        print("Added:", subject)
except URLError as error:
    sys.exit(f"Could not add tickets ({error}). Is run.py running?")
print("Done. Refresh http://127.0.0.1:5000")
