from datetime import date, datetime, timezone

from flask import abort, request


def utcnow():
    """Current UTC time, without microseconds, as MySQL DATETIME stores it."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def serialize(row):
    """Turn datetimes into ISO-8601 UTC strings."""
    return {
        key: value.isoformat() + "Z" if isinstance(value, datetime) else value
        for key, value in row.items()
    }


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Request body must be a JSON object")
    return data


def text_field(data, name, max_length):
    value = data.get(name)
    if not isinstance(value, str) or not value.strip():
        abort(400, f"'{name}' is required")
    value = value.strip()
    if len(value) > max_length:
        abort(400, f"'{name}' must be at most {max_length} characters")
    return value


def choice(value, name, allowed):
    if value not in allowed:
        abort(400, f"'{name}' must be one of: {', '.join(allowed)}")
    return value


def positive_int(value, name):
    # bool is a subclass of int, so exclude it explicitly
    if isinstance(value, bool) or not str(value).isdecimal() or int(value) < 1:
        abort(400, f"'{name}' must be a positive integer")
    return int(value)


def date_arg(name, default):
    raw = request.args.get(name)
    if not raw:
        return default
    try:
        return date.fromisoformat(raw)
    except ValueError:
        abort(400, f"'{name}' must be a date in YYYY-MM-DD format")
