import csv
import io
from datetime import datetime, time, timedelta

from flask import Blueprint, Response, abort, jsonify

from ..db import transaction
from ..utils import date_arg, serialize, utcnow

bp = Blueprint("reports", __name__)


def period():
    """Read ?from=&to= (inclusive UTC dates, default: last 30 days)."""
    end = date_arg("to", utcnow().date())
    start = date_arg("from", end - timedelta(days=30))
    if start > end:
        abort(400, "'from' must not be after 'to'")
    return (start, end,
            datetime.combine(start, time.min),
            datetime.combine(end + timedelta(days=1), time.min))


METRICS = """
    COUNT(*) AS resolved,
    ROUND(AVG(TIMESTAMPDIFF(SECOND, t.created_at, t.resolved_at)) / 3600, 2)
        AS avg_resolution_hours,
    ROUND(100 * AVG(t.resolved_at <= t.due_at), 1) AS sla_met_percent
"""
IN_PERIOD = " WHERE t.resolved_at >= %s AND t.resolved_at < %s "


def numbers(row):
    """MySQL returns DECIMAL for AVG/ROUND; convert so JSON holds numbers."""
    for key in ("avg_resolution_hours", "sla_met_percent"):
        if row[key] is not None:
            row[key] = float(row[key])
    return row


@bp.get("/summary")
def summary():
    """Current counts across all tickets."""
    with transaction() as cur:
        result = {}
        for field in ("status", "priority", "category"):
            cur.execute(f"SELECT {field} AS k, COUNT(*) AS n FROM tickets GROUP BY {field}")
            result[f"by_{field}"] = {r["k"]: r["n"] for r in cur.fetchall()}
        cur.execute(
            "SELECT COUNT(*) AS n FROM tickets WHERE resolved_at IS NULL "
            "AND status <> 'closed' AND due_at < %s", (utcnow(),))
        result["overdue"] = cur.fetchone()["n"]
    result["total"] = sum(result["by_status"].values())
    return jsonify(result)


@bp.get("/resolution")
def resolution():
    start, end, since, until = period()
    with transaction() as cur:
        cur.execute(f"SELECT {METRICS} FROM tickets t {IN_PERIOD}", (since, until))
        overall = numbers(cur.fetchone())
        cur.execute(
            f"SELECT t.priority, {METRICS} FROM tickets t {IN_PERIOD}"
            "GROUP BY t.priority", (since, until))
        by_priority = [numbers(r) for r in cur.fetchall()]
        cur.execute(
            f"SELECT u.id AS agent_id, u.name AS agent_name, {METRICS} "
            f"FROM tickets t JOIN users u ON u.id = t.agent_id {IN_PERIOD}"
            "GROUP BY u.id, u.name ORDER BY resolved DESC, u.id", (since, until))
        by_agent = [numbers(r) for r in cur.fetchall()]
    return jsonify({"from": start.isoformat(), "to": end.isoformat(),
                    "overall": overall, "by_priority": by_priority,
                    "by_agent": by_agent})


def safe_cell(value):
    """Stop spreadsheet apps from running user text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


@bp.get("/resolution.csv")
def resolution_csv():
    start, end, since, until = period()
    columns = ["id", "subject", "category", "priority", "status", "agent_name",
               "created_at", "due_at", "resolved_at", "resolution_notes"]
    with transaction() as cur:
        cur.execute(
            "SELECT t.*, u.name AS agent_name FROM tickets t "
            f"LEFT JOIN users u ON u.id = t.agent_id {IN_PERIOD}"
            "ORDER BY t.resolved_at, t.id", (since, until))
        rows = [serialize(r) for r in cur.fetchall()]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    writer.writerows([safe_cell(row[c]) for c in columns] for row in rows)
    return Response(
        out.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition":
                 f"attachment; filename=resolution_{start}_{end}.csv"})
