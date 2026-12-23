"""End-to-end tests against a real MySQL server, in a throwaway database."""
import os
import unittest

import mysql.connector

import local_db
from app import create_app
from config import Config
from init_db import init_db

TEST_DB = os.getenv("TEST_DB_NAME", "support_desk_test")


def drop_test_db():
    conn = mysql.connector.connect(
        host=Config.DB_HOST, port=Config.DB_PORT,
        user=Config.DB_USER, password=Config.DB_PASSWORD)
    conn.cursor().execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
    conn.close()


def setUpModule():
    local_db.start()


class TicketApiTest(unittest.TestCase):
    def setUp(self):
        if not TEST_DB.endswith("_test"):
            self.fail("TEST_DB_NAME must end with _test (it gets dropped)")
        drop_test_db()
        init_db(TEST_DB, seed=True)  # ids: 1 admin, 2-3 agents, 4 customer
        self.api = create_app({"DB_NAME": TEST_DB}).test_client()

    def tearDown(self):
        drop_test_db()

    def new_ticket(self, **extra):
        body = {"subject": "Cannot log in", "description": "Error 500",
                "customer_id": 4, **extra}
        res = self.api.post("/api/tickets", json=body)
        self.assertEqual(res.status_code, 201, res.json)
        return res.json["id"]

    def patch(self, ticket_id, action, body, expected=200):
        res = self.api.patch(f"/api/tickets/{ticket_id}/{action}", json=body)
        self.assertEqual(res.status_code, expected, res.json)
        return res.json

    def test_full_lifecycle_and_reports(self):
        tid = self.new_ticket(priority="high", subject="=1+1")
        self.assertEqual(self.patch(tid, "assign", {"agent_id": 2})["status"], "assigned")
        self.patch(tid, "status", {"status": "in_progress"})
        self.patch(tid, "status", {"status": "resolved"}, 400)  # notes required
        self.patch(tid, "status", {"status": "resolved", "resolution_notes": "Fixed"})
        res = self.api.post(f"/api/tickets/{tid}/comments",
                            json={"author_id": 4, "body": "Thanks"})
        self.assertEqual(res.status_code, 201)

        report = self.api.get("/api/reports/resolution").json
        self.assertEqual(report["overall"]["resolved"], 1)
        self.assertEqual(report["overall"]["sla_met_percent"], 100.0)
        self.assertEqual(report["by_agent"][0]["agent_id"], 2)
        self.assertIn("'=1+1", self.api.get("/api/reports/resolution.csv").text)

        self.patch(tid, "status", {"status": "closed"})
        self.patch(tid, "status", {"status": "in_progress"}, 409)
        history = self.api.get(f"/api/tickets/{tid}").json["history"]
        self.assertGreaterEqual(len(history), 5)

    def test_reopen_removes_ticket_from_report(self):
        tid = self.new_ticket()
        self.patch(tid, "assign", {"auto": True})
        self.patch(tid, "status", {"status": "resolved", "resolution_notes": "ok"})
        self.assertIsNone(self.patch(tid, "status", {"status": "in_progress"})["resolved_at"])
        self.assertEqual(self.api.get("/api/reports/resolution").json["overall"]["resolved"], 0)

    def test_auto_assign_balances_load(self):
        first, second = self.new_ticket(), self.new_ticket()
        a = self.patch(first, "assign", {"auto": True})["agent_id"]
        b = self.patch(second, "assign", {"auto": True})["agent_id"]
        self.assertEqual({a, b}, {2, 3})

    def test_priority_filters_and_summary(self):
        tid = self.new_ticket(priority="low")
        before = self.api.get(f"/api/tickets/{tid}").json["due_at"]
        self.assertLess(self.patch(tid, "priority", {"priority": "urgent"})["due_at"], before)
        self.assertEqual(self.api.get("/api/tickets?priority=urgent").json["total"], 1)
        self.assertEqual(self.api.get("/api/reports/summary").json["total"], 1)

    def test_web_pages(self):
        tid = self.new_ticket(subject="<script>x</script>")
        self.patch(tid, "assign", {"auto": True})
        for url in ("/", "/?status=assigned", f"/tickets/{tid}"):
            res = self.api.get(url)
            self.assertEqual(res.status_code, 200)
            self.assertNotIn("<script>x", res.text)

    def test_web_forms(self):
        def post(url, **form):
            res = self.api.post(url, data=form, follow_redirects=True)
            self.assertEqual(res.status_code, 200, url)
            return res.text

        post("/samples")
        self.assertEqual(self.api.get("/api/reports/summary").json["total"], 6)
        page = post("/tickets/new", subject="Web ticket", description="d",
                    customer_id="4", category="general", priority="low")
        self.assertIn("Web ticket", page)
        post("/tickets/7/assign", agent_id="auto")
        post("/tickets/7/status", status="in_progress")
        post("/tickets/7/priority", priority="urgent")
        post("/tickets/7/comments", author_id="4", body="Any news?")
        post("/tickets/7/status", status="resolved", resolution_notes="Done")
        ticket = self.api.get("/api/tickets/7").json
        self.assertEqual((ticket["status"], ticket["priority"]), ("resolved", "urgent"))
        self.assertIn("Cannot assign", post("/tickets/7/assign", agent_id="2"))
        res = self.api.post("/samples", headers={"Origin": "http://evil.example"})
        self.assertEqual(res.status_code, 403)

    def test_validation_errors(self):
        self.assertEqual(self.api.post("/api/tickets", json={}).status_code, 400)
        self.assertEqual(self.api.get("/api/tickets?page=abc").status_code, 400)
        self.assertEqual(self.api.get("/api/tickets/999").status_code, 404)
        self.assertEqual(self.api.get("/api/reports/resolution?from=x").status_code, 400)
        dup = {"name": "A", "email": "admin@example.com", "role": "admin"}
        self.assertEqual(self.api.post("/api/users", json=dup).status_code, 409)
        tid = self.new_ticket()
        self.patch(tid, "assign", {"agent_id": 4}, 400)  # a customer
        self.patch(tid, "status", {"status": "resolved"}, 409)  # not assigned


if __name__ == "__main__":
    unittest.main()
