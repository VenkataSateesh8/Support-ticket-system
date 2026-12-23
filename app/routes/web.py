"""Read-only web pages that show the data in a friendly way."""
from datetime import datetime, timezone

from flask import Blueprint, render_template, request

from ..db import transaction
from . import reports, tickets

bp = Blueprint("web", __name__)


@bp.app_template_filter("local")
def local_time(value):
    """Show a stored UTC time in this computer's time zone."""
    if not value:
        return "-"
    return value.replace(tzinfo=timezone.utc).astimezone().strftime("%d %b %Y, %I:%M %p")


@bp.app_template_filter("label")
def label(value):
    return str(value).replace("_", " ").title()


@bp.get("/")
def dashboard():
    status = request.args.get("status")
    if status not in tickets.STATUSES:
        status = None
    sql = ("SELECT t.*, c.name AS customer, a.name AS agent FROM tickets t "
           "JOIN users c ON c.id = t.customer_id "
           "LEFT JOIN users a ON a.id = t.agent_id")
    params = []
    if status:
        sql += " WHERE t.status = %s"
        params.append(status)
    with transaction() as cur:
        cur.execute(sql + " ORDER BY t.id DESC LIMIT 100", params)
        rows = cur.fetchall()
    return render_template(
        "dashboard.html", tickets=rows, selected=status,
        statuses=tickets.STATUSES,
        summary=reports.summary().get_json(),
        report=reports.resolution().get_json(),
    )


@bp.get("/tickets/<int:ticket_id>")
def ticket_page(ticket_id):
    with transaction() as cur:
        ticket = tickets.fetch_ticket(cur, ticket_id)
        cur.execute("SELECT id, name FROM users")
        names = {str(u["id"]): u["name"] for u in cur.fetchall()}
        cur.execute("SELECT * FROM ticket_comments WHERE ticket_id = %s ORDER BY id",
                    (ticket_id,))
        comments = cur.fetchall()
        cur.execute("SELECT * FROM ticket_history WHERE ticket_id = %s ORDER BY id",
                    (ticket_id,))
        history = cur.fetchall()
    return render_template("ticket.html", t=ticket, names=names,
                           comments=comments, history=history)
