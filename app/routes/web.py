"""Web pages. Every change made here goes through the REST API."""
from datetime import datetime, timezone

from flask import (Blueprint, abort, current_app, flash, redirect,
                   render_template, request, url_for)

from demo import add_samples

from ..db import transaction
from . import reports, tickets

bp = Blueprint("web", __name__)


class ApiError(Exception):
    pass


def send(method, path, body):
    """Call this app's own REST API, so the same checks and rules apply."""
    response = current_app.test_client().open("/api" + path, method=method, json=body)
    if response.status_code >= 400:
        raise ApiError(response.get_json()["error"])
    return response.get_json()


def active_users(cur, role=None):
    cur.execute("SELECT id, name, role FROM users WHERE is_active ORDER BY id")
    return [u for u in cur.fetchall() if role in (None, u["role"])]


@bp.before_request
def block_other_sites():
    """Stop other websites from submitting these forms in your browser."""
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and origin != request.host_url.rstrip("/"):
        abort(403, "Form submitted from another site")


@bp.post("/tickets/new")
def new_ticket():
    try:
        ticket = send("POST", "/tickets", request.form.to_dict())
    except ApiError as error:
        flash(str(error), "error")
        return redirect(url_for("web.dashboard"))
    flash("Ticket created. Now assign it to an agent.", "ok")
    return redirect(url_for("web.ticket_page", ticket_id=ticket["id"]))


@bp.post("/samples")
def samples():
    with transaction() as cur:
        customers = active_users(cur, "customer")
    try:
        if not customers:
            raise ApiError("Add a customer first")
        add_samples(send, customers[0]["id"])
        flash("Sample tickets added.", "ok")
    except ApiError as error:
        flash(str(error), "error")
    return redirect(url_for("web.dashboard"))


@bp.post("/tickets/<int:ticket_id>/<any(assign, status, priority, comments):action>")
def ticket_action(ticket_id, action):
    body = request.form.to_dict()
    if action == "assign" and body.get("agent_id") == "auto":
        body = {"auto": True}
    try:
        send("POST" if action == "comments" else "PATCH",
             f"/tickets/{ticket_id}/{action}", body)
        flash("Saved.", "ok")
    except ApiError as error:
        flash(str(error), "error")
    return redirect(url_for("web.ticket_page", ticket_id=ticket_id))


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
        customers = active_users(cur, "customer")
    return render_template(
        "dashboard.html", tickets=rows, selected=status,
        statuses=tickets.STATUSES,
        customers=customers, categories=tickets.CATEGORIES,
        priorities=tickets.PRIORITIES,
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
        users = active_users(cur)
    return render_template("ticket.html", t=ticket, names=names,
                           comments=comments, history=history, users=users,
                           next_statuses=tickets.TRANSITIONS[ticket["status"]],
                           priorities=tickets.PRIORITIES)
