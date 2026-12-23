# Customer Support Ticket Management System

REST API built with Python, Flask and MySQL.

## Features
- Create tickets and assign them to agents (manually or to the least-loaded agent)
- Track status and priority, with a change history and comments
- SLA due time by priority: urgent 4h, high 8h, medium 24h, low 72h
- Resolution reports (JSON and CSV): average resolution time and SLA met %

## Quick start (Windows)
Double-click `start.bat`. The dashboard opens in your browser.
On the dashboard you can create tickets or click **Add sample tickets**. Open a
ticket to assign it, change its priority or status, resolve it and comment.
The pages send every change through the REST API. (`python demo.py` also adds
samples from the command line.)

## Setup
Needs Python 3.9+ and MySQL 8 installed. No MySQL password is needed.

    pip install -r requirements.txt
    python run.py                   # http://127.0.0.1:5000

`run.py` starts a private MySQL server on port 3307 with its own data folder
(`support_desk_mysql` in your local app data or home folder), creates the tables
and adds sample users: 1 admin, 2 and 3 agents, 4 customer. The first run takes
longer. Your installed MySQL service is not touched.

The database keeps running after you stop the API. To stop it:

    python local_db.py stop

This database has no password and accepts connections from this computer only.
Use it for development and demos, not for real customer data.

## Structure
    run.py            starts the database and the server
    local_db.py       private password-free MySQL server
    config.py         settings and SLA hours
    schema.sql        tables: users, tickets, ticket_comments, ticket_history
    demo.py           adds sample tickets
    start.bat         one-click start on Windows
    init_db.py        creates the database
    app/__init__.py   app factory and JSON error handling
    app/db.py         MySQL connection and transactions
    app/utils.py      input validation
    app/routes/       users.py, tickets.py, reports.py, web.py
    app/templates/    dashboard and ticket pages
    tests/            end-to-end tests

## Endpoints
| Method | URL | Purpose |
|---|---|---|
| GET | /api/health | Server check |
| POST | /api/users | Create user: name, email, role |
| GET | /api/users?role=agent | List users |
| POST | /api/tickets | Create: subject, description, customer_id, category?, priority? |
| GET | /api/tickets | List. Filters: status, priority, category, agent_id, customer_id, overdue=true, page, per_page |
| GET | /api/tickets/{id} | Details, comments, history |
| PATCH | /api/tickets/{id}/assign | {"agent_id": 2} or {"auto": true} |
| PATCH | /api/tickets/{id}/status | {"status": "...", "resolution_notes": "..."} (notes needed to resolve) |
| PATCH | /api/tickets/{id}/priority | {"priority": "urgent"} |
| POST | /api/tickets/{id}/comments | author_id, body |
| GET | /api/reports/summary | Counts and overdue tickets |
| GET | /api/reports/resolution?from=YYYY-MM-DD&to=YYYY-MM-DD | Resolution report (default last 30 days) |
| GET | /api/reports/resolution.csv | Same period as CSV |

All times and report dates are in UTC.

## Status flow
    open -> assigned -> in_progress <-> on_hold -> resolved -> closed
Assigned and on_hold tickets can also be resolved directly; a resolved ticket
can be reopened (in_progress); an open ticket can be closed.

## Try it (macOS / Linux / Git Bash)
    curl -X POST http://127.0.0.1:5000/api/tickets -H "Content-Type: application/json" \
      -d '{"subject":"Refund not received","description":"Charged twice","customer_id":4,"priority":"high"}'
    curl -X PATCH http://127.0.0.1:5000/api/tickets/1/assign -H "Content-Type: application/json" -d '{"auto":true}'
    curl -X PATCH http://127.0.0.1:5000/api/tickets/1/status -H "Content-Type: application/json" \
      -d '{"status":"resolved","resolution_notes":"Refund issued"}'
    curl http://127.0.0.1:5000/api/reports/resolution

Postman works too: choose Body > raw > JSON.

## Tests
    python -m unittest discover -s tests -t . -v
Starts the database if needed and uses a separate one, support_desk_test, which is dropped after each test.

## Limitations
There is no login or authorisation: anyone who can reach the API can use it,
and author_id is trusted as sent. Add authentication before real deployment.
The built-in Flask server is for development only.
