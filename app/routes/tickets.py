from datetime import timedelta

from flask import Blueprint, abort, current_app, jsonify, request

from ..db import transaction
from ..utils import (choice, json_body, positive_int, serialize,
                     text_field, utcnow)

bp = Blueprint("tickets", __name__)

CATEGORIES = ("technical", "billing", "account", "general")
PRIORITIES = ("low", "medium", "high", "urgent")
STATUSES = ("open", "assigned", "in_progress", "on_hold", "resolved", "closed")

# Which status changes are allowed. 'assigned' is set only by assignment.
TRANSITIONS = {
    "open": ("closed",),
    "assigned": ("in_progress", "on_hold", "resolved"),
    "in_progress": ("on_hold", "resolved"),
    "on_hold": ("in_progress", "resolved"),
    "resolved": ("closed", "in_progress"),  # in_progress = reopen
    "closed": (),
}


def fetch_ticket(cur, ticket_id, lock=False):
    cur.execute(
        "SELECT * FROM tickets WHERE id = %s" + (" FOR UPDATE" if lock else ""),
        (ticket_id,),
    )
    return cur.fetchone() or abort(404, "Ticket not found")


def require_user(cur, user_id, role=None):
    cur.execute("SELECT * FROM users WHERE id = %s AND is_active", (user_id,))
    user = cur.fetchone()
    if not user or (role and user["role"] != role):
        abort(400, f"No active {role or 'user'} with id {user_id}")
    return user


def update_ticket(cur, ticket, changes):
    """Apply changes to a ticket and record status/priority/agent history."""
    now = utcnow()
    changes["updated_at"] = now
    # Column names come from this module only, never from the request
    assignments = ", ".join(f"{column} = %s" for column in changes)
    cur.execute(
        f"UPDATE tickets SET {assignments} WHERE id = %s",
        (*changes.values(), ticket["id"]),
    )
    for field in ("status", "priority", "agent_id"):
        if field in changes and changes[field] != ticket[field]:
            old = ticket[field]
            cur.execute(
                "INSERT INTO ticket_history "
                "(ticket_id, field, old_value, new_value, changed_at) "
                "VALUES (%s,%s,%s,%s,%s)",
                (ticket["id"], field, None if old is None else str(old),
                 str(changes[field]), now),
            )


@bp.post("")
def create_ticket():
    data = json_body()
    subject = text_field(data, "subject", 200)
    description = text_field(data, "description", 5000)
    category = choice(data.get("category", "general"), "category", CATEGORIES)
    priority = choice(data.get("priority", "medium"), "priority", PRIORITIES)
    customer_id = positive_int(data.get("customer_id"), "customer_id")
    now = utcnow()
    due = now + timedelta(hours=current_app.config["SLA_HOURS"][priority])
    with transaction() as cur:
        require_user(cur, customer_id, "customer")
        cur.execute(
            "INSERT INTO tickets (subject, description, category, priority, "
            "customer_id, created_at, updated_at, due_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (subject, description, category, priority, customer_id, now, now, due),
        )
        ticket = fetch_ticket(cur, cur.lastrowid)
    return jsonify(serialize(ticket)), 201


@bp.get("")
def list_tickets():
    where, params = [], []
    for name, allowed in (("status", STATUSES), ("priority", PRIORITIES),
                          ("category", CATEGORIES)):
        value = request.args.get(name)
        if value:
            where.append(f"{name} = %s")
            params.append(choice(value, name, allowed))
    for name in ("agent_id", "customer_id"):
        value = request.args.get(name)
        if value:
            where.append(f"{name} = %s")
            params.append(positive_int(value, name))
    if request.args.get("overdue") == "true":
        where.append("resolved_at IS NULL AND status <> 'closed' AND due_at < %s")
        params.append(utcnow())

    page = positive_int(request.args.get("page", 1), "page")
    per_page = min(positive_int(request.args.get("per_page", 20), "per_page"), 100)
    clause = " WHERE " + " AND ".join(where) if where else ""
    with transaction() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM tickets" + clause, params)
        total = cur.fetchone()["total"]
        cur.execute(
            "SELECT * FROM tickets" + clause +
            " ORDER BY FIELD(priority,'urgent','high','medium','low'), created_at, id"
            " LIMIT %s OFFSET %s",
            (*params, per_page, (page - 1) * per_page),
        )
        items = [serialize(row) for row in cur.fetchall()]
    return jsonify(total=total, page=page, per_page=per_page, items=items)


@bp.get("/<int:ticket_id>")
def get_ticket(ticket_id):
    with transaction() as cur:
        ticket = serialize(fetch_ticket(cur, ticket_id))
        for key, table in (("comments", "ticket_comments"), ("history", "ticket_history")):
            cur.execute(f"SELECT * FROM {table} WHERE ticket_id = %s ORDER BY id",
                        (ticket_id,))
            ticket[key] = [serialize(row) for row in cur.fetchall()]
    return jsonify(ticket)


@bp.patch("/<int:ticket_id>/assign")
def assign_ticket(ticket_id):
    """Body: {"agent_id": 2} or {"auto": true} for the least-loaded agent."""
    data = json_body()
    auto = data.get("auto") is True
    agent_id = None if auto else positive_int(data.get("agent_id"), "agent_id")
    with transaction() as cur:
        ticket = fetch_ticket(cur, ticket_id, lock=True)
        if ticket["status"] in ("resolved", "closed"):
            abort(409, f"Cannot assign a {ticket['status']} ticket")
        if auto:
            cur.execute(
                "SELECT u.id FROM users u LEFT JOIN tickets t ON t.agent_id = u.id "
                "AND t.status IN ('assigned','in_progress','on_hold') "
                "WHERE u.role = 'agent' AND u.is_active "
                "GROUP BY u.id ORDER BY COUNT(t.id), u.id LIMIT 1"
            )
            agent = cur.fetchone() or abort(409, "No active agents available")
            agent_id = agent["id"]
        else:
            require_user(cur, agent_id, "agent")
        changes = {"agent_id": agent_id}
        if ticket["status"] == "open":
            changes["status"] = "assigned"
        update_ticket(cur, ticket, changes)
        return jsonify(serialize(fetch_ticket(cur, ticket_id)))


@bp.patch("/<int:ticket_id>/status")
def change_status(ticket_id):
    data = json_body()
    new = choice(data.get("status"), "status", STATUSES)
    with transaction() as cur:
        ticket = fetch_ticket(cur, ticket_id, lock=True)
        current = ticket["status"]
        if new not in TRANSITIONS[current]:
            allowed = ", ".join(TRANSITIONS[current]) or "none"
            abort(409, f"Cannot change '{current}' to '{new}'. Allowed: {allowed}")
        changes = {"status": new}
        if new == "resolved":
            changes["resolution_notes"] = text_field(data, "resolution_notes", 5000)
            changes["resolved_at"] = utcnow()
        elif new == "closed":
            changes["closed_at"] = utcnow()
        elif current == "resolved":  # reopened
            changes["resolved_at"] = None
        update_ticket(cur, ticket, changes)
        return jsonify(serialize(fetch_ticket(cur, ticket_id)))


@bp.patch("/<int:ticket_id>/priority")
def change_priority(ticket_id):
    priority = choice(json_body().get("priority"), "priority", PRIORITIES)
    with transaction() as cur:
        ticket = fetch_ticket(cur, ticket_id, lock=True)
        if ticket["status"] in ("resolved", "closed"):
            abort(409, f"Cannot reprioritise a {ticket['status']} ticket")
        hours = current_app.config["SLA_HOURS"][priority]
        update_ticket(cur, ticket, {
            "priority": priority,
            "due_at": ticket["created_at"] + timedelta(hours=hours),
        })
        return jsonify(serialize(fetch_ticket(cur, ticket_id)))


@bp.post("/<int:ticket_id>/comments")
def add_comment(ticket_id):
    data = json_body()
    author_id = positive_int(data.get("author_id"), "author_id")
    body = text_field(data, "body", 5000)
    with transaction() as cur:
        ticket = fetch_ticket(cur, ticket_id, lock=True)
        if ticket["status"] == "closed":
            abort(409, "Cannot comment on a closed ticket")
        author = require_user(cur, author_id)
        if author["role"] == "customer" and author_id != ticket["customer_id"]:
            abort(403, "Customers can comment only on their own tickets")
        cur.execute(
            "INSERT INTO ticket_comments (ticket_id, author_id, body, created_at) "
            "VALUES (%s,%s,%s,%s)",
            (ticket_id, author_id, body, utcnow()),
        )
        comment_id = cur.lastrowid
        update_ticket(cur, ticket, {})
    return jsonify(id=comment_id, ticket_id=ticket_id, author_id=author_id, body=body), 201
