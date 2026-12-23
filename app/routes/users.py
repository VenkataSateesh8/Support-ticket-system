from flask import Blueprint, abort, jsonify, request
from mysql.connector import IntegrityError

from ..db import transaction
from ..utils import choice, json_body, serialize, text_field, utcnow

bp = Blueprint("users", __name__)
ROLES = ("customer", "agent", "admin")


@bp.post("")
def create_user():
    data = json_body()
    name = text_field(data, "name", 100)
    email = text_field(data, "email", 150).lower()
    role = choice(data.get("role"), "role", ROLES)
    if "@" not in email:
        abort(400, "'email' is not valid")
    try:
        with transaction() as cur:
            cur.execute(
                "INSERT INTO users (name, email, role, created_at) VALUES (%s,%s,%s,%s)",
                (name, email, role, utcnow()),
            )
            user_id = cur.lastrowid
    except IntegrityError:
        abort(409, "A user with this email already exists")
    return jsonify(id=user_id, name=name, email=email, role=role), 201


@bp.get("")
def list_users():
    sql, params = "SELECT * FROM users", []
    role = request.args.get("role")
    if role:
        sql += " WHERE role = %s"
        params.append(choice(role, "role", ROLES))
    with transaction() as cur:
        cur.execute(sql + " ORDER BY id", params)
        return jsonify([serialize(row) for row in cur.fetchall()])
